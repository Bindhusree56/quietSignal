"""FastAPI entrypoint for QuietSignal Sentiment Backtesting & Explainability Engine."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path
import sys
from typing import Any, AsyncIterator, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.backtest.engine import BacktestConfig, run_backtest
from app.config import get_settings
from app.db import database
from app.explain.summarizer import explain_anomaly_date
from app.ingestion.pipeline import detect_market, get_exchange_tz, run_ingestion
from app.middleware.http import RequestContextMiddleware, register_exception_handlers
from app.nlp.finbert_engine import aggregate_daily_sentiment
from app.schemas import (
    AnomaliesResponse,
    ArticlesResponse,
    BacktestRequest,
    BacktestResponse,
    ExplainRequest,
    ExplainResponse,
    HealthResponse,
    IngestRequest,
    IngestResponse,
    TickerInfo,
    TickersResponse,
)

APP_VERSION = "1.0.0"
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

CURATED_TICKERS: Dict[str, str] = {
    "AAPL": "Apple Inc.",
    "NVDA": "NVIDIA Corporation",
    "TSLA": "Tesla, Inc.",
    "TCS.NS": "Tata Consultancy Services",
    "RELIANCE.NS": "Reliance Industries",
}

WINDOW_DAYS: Dict[str, int] = {
    "6M": 183,
    "1Y": 365,
    "2Y": 730,
}

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.quietsignal_log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize SQLite WAL schema and seed offline demo data if DB is empty."""
    database.init_db()
    if os.environ.get("QUIETSIGNAL_AUTO_SEED", "1") == "1" and not database.list_cached_tickers():
        try:
            backend_dir = str(Path(__file__).resolve().parents[1])
            if backend_dir not in sys.path:
                sys.path.insert(0, backend_dir)
            from scripts.seed_demo import seed_database

            seed_database(force_mock=True)
            logging.getLogger(__name__).info("Auto-seeded empty SQLite database with offline demo data.")
        except Exception as exc:
            logging.getLogger(__name__).warning("Auto-seed skipped: %s", exc)
    yield


app = FastAPI(
    title="QuietSignal API",
    version=APP_VERSION,
    description="Point-in-time quantitative sentiment backtesting and explainability engine.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestContextMiddleware)
register_exception_handlers(app)


def _resolve_date_bounds(
    ticker: str,
    window: Optional[str],
    start_date: Optional[str],
    end_date: Optional[str],
) -> tuple[Optional[str], Optional[str]]:
    if start_date or end_date:
        return start_date, end_date
    days = WINDOW_DAYS.get(window or "1Y", 365)
    all_prices = database.get_prices(ticker)
    if all_prices.empty:
        end_dt = date.today()
    else:
        end_dt = date.fromisoformat(str(all_prices["trade_date"].iloc[-1])[:10])
    start_dt = end_dt - timedelta(days=days)
    return start_dt.isoformat(), end_dt.isoformat()


@app.get("/", include_in_schema=False)
def root() -> Any:
    """Serve built React SPA when present, otherwise return API health JSON."""
    index_file = FRONTEND_DIST / "index.html"
    if index_file.is_file():
        return FileResponse(index_file)
    return {"status": "ok", "service": "QuietSignal API", "health": "/api/health", "docs": "/docs"}


@app.get("/api/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    """Verify database connectivity and runtime configuration."""
    db_ok = True
    try:
        with database.db_session() as conn:
            conn.execute("SELECT 1").fetchone()
    except Exception:
        db_ok = False

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        db_ok=db_ok,
        finbert_mode=settings.quietsignal_finbert_mode,
        llm_provider=settings.quietsignal_llm_provider,
        version=APP_VERSION,
    )


@app.get("/api/tickers", response_model=TickersResponse)
def get_tickers() -> TickersResponse:
    """Return curated defaults merged with cached SQLite ticker coverage metadata."""
    cached_rows = {row["ticker"]: row for row in database.list_cached_tickers()}
    ordered_symbols: List[str] = list(CURATED_TICKERS.keys()) + [
        sym for sym in sorted(cached_rows.keys()) if sym not in CURATED_TICKERS
    ]

    tickers: List[TickerInfo] = []
    for sym in ordered_symbols:
        market = detect_market(sym)
        meta = cached_rows.get(sym, {})
        tickers.append(
            TickerInfo(
                ticker=sym,
                name=CURATED_TICKERS.get(sym, sym),
                market="IN" if market == "IN" else "US",
                exchange_tz=meta.get("exchange_tz") or get_exchange_tz(sym),
                default_friction_preset="india_nse_delivery" if market == "IN" else "us_retail",
                default_risk_free_rate=0.065 if market == "IN" else 0.04,
                price_rows=int(meta.get("price_rows", 0)),
                news_count=int(meta.get("news_count", 0)),
                min_trade_date=meta.get("min_trade_date"),
                max_trade_date=meta.get("max_trade_date"),
                latest_source=meta.get("latest_source"),
                model_version=meta.get("model_version"),
                is_curated=sym in CURATED_TICKERS,
            )
        )
    return TickersResponse(tickers=tickers)


@app.post("/api/ingest", response_model=IngestResponse)
def post_ingest(payload: IngestRequest) -> IngestResponse:
    """Ingest OHLCV prices and news, PIT-align, deduplicate, and score sentiment."""
    result = run_ingestion(
        ticker=payload.ticker,
        start_date=payload.start_date,
        end_date=payload.end_date,
        provider_name=payload.news_provider or settings.quietsignal_news_provider,
    )
    return IngestResponse(**result)


@app.post("/api/backtest", response_model=BacktestResponse)
def post_backtest(payload: BacktestRequest) -> BacktestResponse:
    """Run causal sentiment backtest against cached SQLite prices and scored headlines."""
    symbol = payload.ticker.upper().strip()
    start_bound, end_bound = _resolve_date_bounds(
        symbol, payload.window, payload.start_date, payload.end_date
    )

    prices_df = database.get_prices(symbol, start_date=start_bound, end_date=end_bound)
    if prices_df.empty and database.get_prices(symbol).empty:
        # Attempt on-demand live ingestion only when ticker has zero cached bars.
        ingest_days = max(365, WINDOW_DAYS.get(payload.window or "1Y", 365))
        fallback_end = end_bound or date.today().isoformat()
        fallback_start = (
            start_bound
            if payload.start_date
            else (date.fromisoformat(fallback_end) - timedelta(days=ingest_days)).isoformat()
        )
        run_ingestion(
            ticker=symbol,
            start_date=fallback_start,
            end_date=fallback_end,
            provider_name=settings.quietsignal_news_provider,
        )
        start_bound, end_bound = _resolve_date_bounds(
            symbol, payload.window, payload.start_date, payload.end_date
        )
        prices_df = database.get_prices(symbol, start_date=start_bound, end_date=end_bound)

    if prices_df.empty:
        raise HTTPException(
            status_code=404,
            detail=f"No price data available for '{symbol}'. Seed demo data or ingest valid symbol.",
        )

    scored_df = database.get_scored_articles(symbol, start_date=start_bound, end_date=end_bound)
    cached_explanations = database.get_cached_explanations_for_ticker(symbol)

    cfg = BacktestConfig(
        initial_capital=payload.initial_capital,
        buy_threshold=payload.buy_threshold,
        sell_threshold=payload.sell_threshold,
        fast_window=payload.fast_window,
        slow_window=payload.slow_window,
        use_crossover_confirm=payload.use_crossover_confirm,
        aggregation_mode=payload.aggregation_mode,
        min_articles=payload.min_articles,
        risk_free_rate_annual=payload.risk_free_rate_annual,
        friction_preset=payload.friction_preset,
        custom_slippage_bps=payload.custom_slippage_bps,
        train_split_pct=payload.train_split_pct,
        anomaly_delta_threshold=payload.anomaly_delta_threshold,
    )

    result = run_backtest(
        ticker=symbol,
        prices_df=prices_df,
        scored_articles_df=scored_df,
        config=cfg,
        cached_explanations=cached_explanations,
    )

    metrics_snapshot = {
        k: result[k]
        for k in (
            "strategy_return_pct",
            "benchmark_return_pct",
            "alpha_vs_benchmark_pct",
            "sharpe_ratio",
            "max_drawdown_pct",
            "closed_trades",
            "win_rate_pct",
            "profit_factor",
            "exposure_pct",
            "total_fees_paid",
        )
    }
    database.save_backtest_run(
        run_id=result["run_id"],
        ticker=symbol,
        params=result["params"],
        metrics=metrics_snapshot,
    )

    return BacktestResponse(**result)


@app.get("/api/anomalies/{ticker}", response_model=AnomaliesResponse)
def get_anomalies(
    ticker: str,
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    delta_threshold: float = Query(default=0.40, ge=0.05, le=2.0),
) -> AnomaliesResponse:
    """Return sentiment anomaly dates sorted newest-first with cached summaries if present."""
    symbol = ticker.upper().strip()
    scored_df = database.get_scored_articles(symbol, start_date=start_date, end_date=end_date)
    daily_df = aggregate_daily_sentiment(scored_df)
    cached_map = database.get_cached_explanations_for_ticker(symbol)

    anomalies: List[Dict[str, Any]] = []
    if not daily_df.empty:
        flagged = daily_df[daily_df["delta_1d"].abs() >= delta_threshold]
        for _, row in flagged.iterrows():
            td = str(row["trade_date"])[:10]
            cached = cached_map.get(td)
            anomalies.append(
                {
                    "trade_date": td,
                    "daily_score": round(float(row["daily_score"]), 4),
                    "delta_score": round(float(row["delta_1d"]), 4),
                    "article_count": int(row["article_count"]),
                    "summary_text": cached["summary_text"] if cached else None,
                    "confidence_label": cached["confidence_label"] if cached else None,
                    "llm_model": cached["llm_model"] if cached else None,
                }
            )
    anomalies.sort(key=lambda item: item["trade_date"], reverse=True)
    return AnomaliesResponse(
        ticker=symbol,
        delta_threshold=delta_threshold,
        anomalies=anomalies,
    )


@app.post("/api/explain", response_model=ExplainResponse)
def post_explain(payload: ExplainRequest) -> ExplainResponse:
    """Return cached or freshly generated grounded explanation for an anomaly date."""
    result = explain_anomaly_date(
        ticker=payload.ticker,
        trade_date=payload.trade_date,
        daily_score=payload.daily_score,
        delta_score=payload.delta_score,
        force_refresh=payload.force_refresh,
    )
    return ExplainResponse(**result)


@app.get("/api/articles/{ticker}", response_model=ArticlesResponse)
def get_articles(
    ticker: str,
    trade_date: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> ArticlesResponse:
    """Return auditable scored articles for a ticker."""
    symbol = ticker.upper().strip()
    articles = database.list_articles(symbol, trade_date=trade_date, limit=limit)
    return ArticlesResponse(ticker=symbol, trade_date=trade_date, articles=articles)


if (FRONTEND_DIST / "assets").is_dir():
    app.mount(
        "/assets",
        StaticFiles(directory=str(FRONTEND_DIST / "assets")),
        name="frontend-assets",
    )


@app.get("/{full_path:path}", include_in_schema=False)
def spa_fallback(full_path: str) -> Any:
    """Serve React SPA routes while preserving 404 for unknown /api paths."""
    if full_path.startswith("api/") or full_path == "api":
        raise HTTPException(status_code=404, detail="API endpoint not found.")
    index_file = FRONTEND_DIST / "index.html"
    if index_file.is_file():
        return FileResponse(index_file)
    raise HTTPException(status_code=404, detail="Not found.")
