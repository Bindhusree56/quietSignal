"""SQLite WAL persistence and repository helpers for QuietSignal."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

import pandas as pd

from app.config import get_settings

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def _resolve_db_path(db_path: Optional[Path] = None) -> Path:
    path = Path(db_path) if db_path is not None else get_settings().db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Create a SQLite connection configured with WAL mode and foreign keys."""
    resolved = _resolve_db_path(db_path)
    conn = sqlite3.connect(str(resolved), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def db_session(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    """Transactional context manager that commits on success and rolls back on failure."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Optional[Path] = None) -> None:
    """Initialize SQLite tables and indexes from schema.sql."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with db_session(db_path) as conn:
        conn.executescript(schema_sql)


def upsert_prices(
    ticker: str,
    df: pd.DataFrame,
    exchange_tz: str,
    source: str = "yfinance",
    db_path: Optional[Path] = None,
) -> int:
    """Upsert OHLCV bars into the prices table. Returns number of rows upserted."""
    if df is None or df.empty:
        return 0

    symbol = ticker.upper()
    records = []
    for _, row in df.iterrows():
        trade_date = str(row["trade_date"])[:10]
        records.append(
            (
                symbol,
                trade_date,
                float(row["open"]),
                float(row["high"]),
                float(row["low"]),
                float(row["close"]),
                int(row["volume"]),
                exchange_tz,
                source,
            )
        )

    with db_session(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO prices (
                ticker, trade_date, open, high, low, close, volume, exchange_tz, source
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(ticker, trade_date) DO UPDATE SET
                open = excluded.open,
                high = excluded.high,
                low = excluded.low,
                close = excluded.close,
                volume = excluded.volume,
                exchange_tz = excluded.exchange_tz,
                source = excluded.source
            """,
            records,
        )
    return len(records)


def delete_prices_by_source(
    ticker: str,
    source: str,
    db_path: Optional[Path] = None,
) -> int:
    """Remove price bars for a ticker matching a specific provenance source."""
    with db_session(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM prices WHERE ticker = ? AND source = ?",
            (ticker.upper(), source),
        )
        return int(cur.rowcount)


def get_prices(
    ticker: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> pd.DataFrame:
    """Fetch cached OHLCV bars for a ticker ordered chronologically."""
    symbol = ticker.upper()
    query = (
        "SELECT ticker, trade_date, open, high, low, close, volume, exchange_tz, source "
        "FROM prices WHERE ticker = ?"
    )
    params: List[Any] = [symbol]
    if start_date:
        query += " AND trade_date >= ?"
        params.append(start_date[:10])
    if end_date:
        query += " AND trade_date <= ?"
        params.append(end_date[:10])
    query += " ORDER BY trade_date ASC"

    with db_session(db_path) as conn:
        rows = conn.execute(query, params).fetchall()

    if not rows:
        return pd.DataFrame(
            columns=[
                "ticker",
                "trade_date",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "exchange_tz",
                "source",
            ]
        )
    return pd.DataFrame([dict(r) for r in rows])


def upsert_articles_and_increment_syndication(
    ticker: str,
    articles: List[Dict[str, Any]],
    db_path: Optional[Path] = None,
) -> int:
    """Insert deduplicated articles or increment syndication_count on canonical_hash conflict.

    Returns the count of newly inserted canonical rows.
    """
    if not articles:
        return 0

    symbol = ticker.upper()
    inserted = 0
    with db_session(db_path) as conn:
        for art in articles:
            inc = max(1, int(art.get("syndication_count", 1)))
            existing = conn.execute(
                "SELECT id, url FROM news_articles WHERE ticker = ? AND canonical_hash = ?",
                (symbol, art["canonical_hash"]),
            ).fetchone()
            if existing is not None:
                incoming_url = art.get("url")
                # Avoid inflating syndication_count when re-ingesting the exact same URL.
                if not incoming_url or incoming_url != existing["url"]:
                    conn.execute(
                        "UPDATE news_articles SET syndication_count = syndication_count + ? WHERE id = ?",
                        (inc, existing["id"]),
                    )
            else:
                conn.execute(
                    """
                    INSERT INTO news_articles (
                        ticker, published_at_utc, effective_trade_date, title,
                        summary, url, source_domain, canonical_hash, syndication_count, provider
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        symbol,
                        art["published_at_utc"],
                        art["effective_trade_date"],
                        art["title"],
                        art.get("summary"),
                        art.get("url"),
                        art.get("source_domain"),
                        art["canonical_hash"],
                        inc,
                        art.get("provider", "unknown"),
                    ),
                )
                inserted += 1
    return inserted


def get_unscored_articles(
    ticker: str,
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Return news_articles lacking a sentiment_scores row for the ticker."""
    symbol = ticker.upper()
    with db_session(db_path) as conn:
        rows = conn.execute(
            """
            SELECT na.*
            FROM news_articles na
            LEFT JOIN sentiment_scores ss ON ss.article_id = na.id
            WHERE na.ticker = ? AND ss.article_id IS NULL
            ORDER BY na.published_at_utc ASC
            """,
            (symbol,),
        ).fetchall()
    return [dict(r) for r in rows]


def upsert_sentiment_scores(
    rows: List[Dict[str, Any]],
    db_path: Optional[Path] = None,
) -> int:
    """Persist FinBERT or mock sentiment probability rows."""
    if not rows:
        return 0

    now_utc = datetime.now(timezone.utc).isoformat()
    payload = [
        (
            int(r["article_id"]),
            str(r["model_version"]),
            float(r["p_positive"]),
            float(r["p_negative"]),
            float(r["p_neutral"]),
            float(r["net_score"]),
            float(r["confidence"]),
            1 if r.get("was_chunked") else 0,
            str(r.get("scored_at_utc") or now_utc),
        )
        for r in rows
    ]
    with db_session(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO sentiment_scores (
                article_id, model_version, p_positive, p_negative, p_neutral,
                net_score, confidence, was_chunked, scored_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(article_id) DO UPDATE SET
                model_version = excluded.model_version,
                p_positive = excluded.p_positive,
                p_negative = excluded.p_negative,
                p_neutral = excluded.p_neutral,
                net_score = excluded.net_score,
                confidence = excluded.confidence,
                was_chunked = excluded.was_chunked,
                scored_at_utc = excluded.scored_at_utc
            """,
            payload,
        )
    return len(payload)


def get_scored_articles(
    ticker: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> pd.DataFrame:
    """Fetch scored articles joined with sentiment probabilities for backtesting."""
    symbol = ticker.upper()
    query = """
        SELECT
            na.id, na.ticker, na.published_at_utc, na.effective_trade_date,
            na.title, na.summary, na.url, na.source_domain,
            na.canonical_hash, na.syndication_count, na.provider,
            ss.model_version, ss.p_positive, ss.p_negative, ss.p_neutral,
            ss.net_score, ss.confidence, ss.was_chunked, ss.scored_at_utc
        FROM news_articles na
        INNER JOIN sentiment_scores ss ON ss.article_id = na.id
        WHERE na.ticker = ?
    """
    params: List[Any] = [symbol]
    if start_date:
        query += " AND na.effective_trade_date >= ?"
        params.append(start_date[:10])
    if end_date:
        query += " AND na.effective_trade_date <= ?"
        params.append(end_date[:10])
    query += " ORDER BY na.effective_trade_date ASC, na.published_at_utc ASC"

    with db_session(db_path) as conn:
        rows = conn.execute(query, params).fetchall()

    if not rows:
        return pd.DataFrame(
            columns=[
                "id",
                "ticker",
                "published_at_utc",
                "effective_trade_date",
                "title",
                "summary",
                "url",
                "source_domain",
                "canonical_hash",
                "syndication_count",
                "provider",
                "model_version",
                "p_positive",
                "p_negative",
                "p_neutral",
                "net_score",
                "confidence",
                "was_chunked",
                "scored_at_utc",
            ]
        )
    return pd.DataFrame([dict(r) for r in rows])


def get_articles_for_date(
    ticker: str,
    trade_date: str,
    limit: int = 50,
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Return scored articles mapped to a specific effective_trade_date ordered by impact."""
    symbol = ticker.upper()
    with db_session(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                na.id, na.ticker, na.published_at_utc, na.effective_trade_date,
                na.title, na.summary, na.url, na.source_domain,
                na.canonical_hash, na.syndication_count, na.provider,
                ss.model_version, ss.p_positive, ss.p_negative, ss.p_neutral,
                ss.net_score, ss.confidence, ss.was_chunked, ss.scored_at_utc
            FROM news_articles na
            LEFT JOIN sentiment_scores ss ON ss.article_id = na.id
            WHERE na.ticker = ? AND na.effective_trade_date = ?
            ORDER BY ABS(COALESCE(ss.net_score, 0.0)) DESC, na.syndication_count DESC, na.published_at_utc DESC
            LIMIT ?
            """,
            (symbol, trade_date[:10], limit),
        ).fetchall()
    return [dict(r) for r in rows]


def list_articles(
    ticker: str,
    trade_date: Optional[str] = None,
    limit: int = 100,
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Return auditable scored articles for a ticker, optionally filtered by date."""
    symbol = ticker.upper()
    query = """
        SELECT
            na.id, na.ticker, na.published_at_utc, na.effective_trade_date,
            na.title, na.summary, na.url, na.source_domain,
            na.canonical_hash, na.syndication_count, na.provider,
            ss.model_version, ss.p_positive, ss.p_negative, ss.p_neutral,
            ss.net_score, ss.confidence, ss.was_chunked, ss.scored_at_utc
        FROM news_articles na
        LEFT JOIN sentiment_scores ss ON ss.article_id = na.id
        WHERE na.ticker = ?
    """
    params: List[Any] = [symbol]
    if trade_date:
        query += " AND na.effective_trade_date = ?"
        params.append(trade_date[:10])
    query += " ORDER BY na.effective_trade_date DESC, na.published_at_utc DESC LIMIT ?"
    params.append(limit)

    with db_session(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def get_cached_explanation(
    ticker: str,
    trade_date: str,
    bundle_hash: str,
    db_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Retrieve a cached explanation for (ticker, trade_date, bundle_hash)."""
    with db_session(db_path) as conn:
        row = conn.execute(
            """
            SELECT *
            FROM explainability_cache
            WHERE ticker = ? AND trade_date = ? AND headline_bundle_hash = ?
            """,
            (ticker.upper(), trade_date[:10], bundle_hash),
        ).fetchone()
    if row is None:
        return None
    data = dict(row)
    data["key_drivers"] = json.loads(data.pop("key_drivers_json"))
    data["cited_article_ids"] = json.loads(data.pop("cited_article_ids"))
    return data


def get_cached_explanations_for_ticker(
    ticker: str,
    db_path: Optional[Path] = None,
) -> Dict[str, Dict[str, Any]]:
    """Return latest cached explanation per trade_date for a ticker."""
    with db_session(db_path) as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM explainability_cache
            WHERE ticker = ?
            ORDER BY created_at_utc DESC
            """,
            (ticker.upper(),),
        ).fetchall()
    result: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        td = row["trade_date"]
        if td not in result:
            item = dict(row)
            item["key_drivers"] = json.loads(item.pop("key_drivers_json"))
            item["cited_article_ids"] = json.loads(item.pop("cited_article_ids"))
            result[td] = item
    return result


def save_explanation(
    ticker: str,
    trade_date: str,
    bundle_hash: str,
    delta_score: float,
    daily_score: float,
    summary_text: str,
    key_drivers: List[str],
    cited_article_ids: List[int],
    confidence_label: str,
    llm_model: str,
    db_path: Optional[Path] = None,
) -> None:
    """Persist an explanation in SQLite cache."""
    now_utc = datetime.now(timezone.utc).isoformat()
    with db_session(db_path) as conn:
        conn.execute(
            """
            INSERT INTO explainability_cache (
                ticker, trade_date, headline_bundle_hash, delta_score, daily_score,
                summary_text, key_drivers_json, cited_article_ids,
                confidence_label, llm_model, created_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(ticker, trade_date, headline_bundle_hash) DO UPDATE SET
                delta_score = excluded.delta_score,
                daily_score = excluded.daily_score,
                summary_text = excluded.summary_text,
                key_drivers_json = excluded.key_drivers_json,
                cited_article_ids = excluded.cited_article_ids,
                confidence_label = excluded.confidence_label,
                llm_model = excluded.llm_model,
                created_at_utc = excluded.created_at_utc
            """,
            (
                ticker.upper(),
                trade_date[:10],
                bundle_hash,
                float(delta_score),
                float(daily_score),
                summary_text,
                json.dumps(key_drivers),
                json.dumps(cited_article_ids),
                confidence_label,
                llm_model,
                now_utc,
            ),
        )


def save_backtest_run(
    run_id: str,
    ticker: str,
    params: Dict[str, Any],
    metrics: Dict[str, Any],
    db_path: Optional[Path] = None,
) -> None:
    """Persist backtest parameter snapshot and summary metrics."""
    now_utc = datetime.now(timezone.utc).isoformat()
    with db_session(db_path) as conn:
        conn.execute(
            """
            INSERT INTO backtest_runs (run_id, ticker, params_json, metrics_json, created_at_utc)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                params_json = excluded.params_json,
                metrics_json = excluded.metrics_json,
                created_at_utc = excluded.created_at_utc
            """,
            (
                run_id,
                ticker.upper(),
                json.dumps(params),
                json.dumps(metrics),
                now_utc,
            ),
        )


def list_cached_tickers(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Aggregate coverage metadata for all tickers cached in SQLite."""
    with db_session(db_path) as conn:
        price_rows = conn.execute(
            """
            SELECT
                ticker,
                COUNT(*) AS price_rows,
                MIN(trade_date) AS min_trade_date,
                MAX(trade_date) AS max_trade_date,
                MAX(exchange_tz) AS exchange_tz,
                MAX(source) AS latest_source
            FROM prices
            GROUP BY ticker
            ORDER BY ticker ASC
            """
        ).fetchall()
        news_rows = conn.execute(
            """
            SELECT
                na.ticker,
                COUNT(*) AS news_count,
                MAX(ss.model_version) AS model_version
            FROM news_articles na
            LEFT JOIN sentiment_scores ss ON ss.article_id = na.id
            GROUP BY na.ticker
            """
        ).fetchall()

    news_map = {r["ticker"]: dict(r) for r in news_rows}
    results: List[Dict[str, Any]] = []
    for row in price_rows:
        item = dict(row)
        n_info = news_map.get(item["ticker"], {})
        item["news_count"] = int(n_info.get("news_count", 0))
        item["model_version"] = n_info.get("model_version")
        results.append(item)
    return results
