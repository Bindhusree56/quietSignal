"""Causal Next-Open sentiment backtest engine with realistic market friction."""

from __future__ import annotations

import math
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from app.ingestion.pipeline import EXCHANGE_META, detect_market
from app.nlp.finbert_engine import aggregate_daily_sentiment

FRICTION_PRESETS: Dict[str, Dict[str, Any]] = {
    "us_retail": {
        "preset": "us_retail",
        "buy_fee_bps": 0.0,
        "sell_fee_bps": 0.3,
        "slippage_bps": 5.0,
        "label": "US Zero-Commission + Slippage",
    },
    "india_nse_delivery": {
        "preset": "india_nse_delivery",
        "buy_fee_bps": 10.5,
        "sell_fee_bps": 10.3,
        "slippage_bps": 5.0,
        "label": "India NSE Delivery (STT 0.1% Buy + 0.1% Sell)",
    },
    "zero_friction": {
        "preset": "zero_friction",
        "buy_fee_bps": 0.0,
        "sell_fee_bps": 0.0,
        "slippage_bps": 0.0,
        "label": "Zero Friction (Theoretical Gross)",
    },
}


@dataclass
class BacktestConfig:
    """Configuration for a causal sentiment backtest run."""

    initial_capital: float = 100_000.0
    buy_threshold: float = 0.35
    sell_threshold: float = -0.25
    fast_window: int = 3
    slow_window: int = 10
    use_crossover_confirm: bool = False
    aggregation_mode: str = "intensity_weighted"
    min_articles: int = 1
    risk_free_rate_annual: float = 0.04
    friction_preset: str = "us_retail"
    custom_slippage_bps: Optional[float] = None
    train_split_pct: float = 0.70
    anomaly_delta_threshold: float = 0.40


def _compute_max_drawdown_pct(equity_values: List[float]) -> float:
    if not equity_values:
        return 0.0
    arr = np.asarray(equity_values, dtype=float)
    peaks = np.maximum.accumulate(arr)
    drawdowns = (arr / np.where(peaks > 0, peaks, 1.0) - 1.0) * 100.0
    return float(np.min(drawdowns))


def _compute_sharpe(equity_values: List[float], risk_free_rate_annual: float) -> float:
    if len(equity_values) < 2:
        return 0.0
    arr = np.asarray(equity_values, dtype=float)
    daily_returns = np.diff(arr) / np.where(arr[:-1] > 0, arr[:-1], 1.0)
    rf_daily = risk_free_rate_annual / 252.0
    excess = daily_returns - rf_daily
    std = float(np.std(excess, ddof=1)) if len(excess) > 1 else 0.0
    if std <= 1e-12:
        return 0.0
    return float((np.mean(excess) / std) * math.sqrt(252.0))


def _index_trigger_articles(scored_articles_df: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
    """Index the highest-impact deduplicated headline per effective_trade_date in one pass."""
    if scored_articles_df is None or scored_articles_df.empty:
        return {}

    indexed: Dict[str, Dict[str, Any]] = {}
    for eff_date, grp in scored_articles_df.groupby("effective_trade_date", sort=False):
        ranked = grp.assign(_abs_score=grp["net_score"].abs()).sort_values(
            by=["_abs_score"], ascending=False
        )
        top = ranked.iloc[0].to_dict()
        indexed[str(eff_date)[:10]] = top
    return indexed


def _build_pit_audit(
    symbol: str,
    signal_meta: Dict[str, Any],
    execution_date: str,
    open_p: float,
    fill_price: float,
) -> Dict[str, Any]:
    """Construct verifiable Point-in-Time look-ahead audit metadata for an executed trade."""
    market = detect_market(symbol)
    meta = EXCHANGE_META[market]
    tz_name = str(meta["tz"])
    close_time = meta["close"]
    exchange_close_cutoff = f"{close_time.strftime('%H:%M')} {tz_name}"

    signal_date = str(signal_meta["signal_date"])[:10]
    art = signal_meta.get("trigger_art")

    trigger_id: Optional[int] = None
    trigger_title: Optional[str] = None
    pub_utc_str: Optional[str] = None
    pub_local_str: Optional[str] = None
    rolled_over = False
    eff_trade_date = signal_date

    if art:
        raw_id = art.get("id")
        if raw_id is not None and not pd.isna(raw_id):
            trigger_id = int(raw_id)
        raw_title = art.get("title")
        if raw_title is not None and not pd.isna(raw_title):
            trigger_title = str(raw_title)
        raw_eff = art.get("effective_trade_date")
        if raw_eff is not None and not pd.isna(raw_eff):
            eff_trade_date = str(raw_eff)[:10]
        raw_pub = art.get("published_at_utc")
        if raw_pub is not None and not pd.isna(raw_pub):
            pub_utc_str = str(raw_pub)
            try:
                utc_dt = datetime.fromisoformat(pub_utc_str.replace("Z", "+00:00"))
                if utc_dt.tzinfo is None:
                    utc_dt = utc_dt.replace(tzinfo=timezone.utc)
                local_dt = utc_dt.astimezone(ZoneInfo(tz_name))
                pub_local_str = local_dt.strftime("%Y-%m-%d %H:%M:%S %Z")
                rolled_over = local_dt.time() >= close_time
            except Exception:
                pub_local_str = None
                rolled_over = False

    return {
        "signal_date": signal_date,
        "signal_sma_fast": float(signal_meta["signal_sma_fast"]),
        "signal_threshold": float(signal_meta["signal_threshold"]),
        "trigger_headline_id": trigger_id,
        "trigger_headline_title": trigger_title,
        "published_at_utc": pub_utc_str,
        "published_at_local": pub_local_str,
        "exchange_close_cutoff": exchange_close_cutoff,
        "rolled_over_after_hours": rolled_over,
        "effective_trade_date": eff_trade_date,
        "execution_date": execution_date,
        "execution_open_price": round(open_p, 4),
        "execution_fill_price": round(fill_price, 4),
        "look_ahead_gap_verified": execution_date > signal_date,
    }


def _simulate_execution_pass(
    symbol: str,
    prices: pd.DataFrame,
    sent_map: Dict[str, Dict[str, Any]],
    articles_by_date: Dict[str, Dict[str, Any]],
    cfg: BacktestConfig,
    buy_fee_rate: float,
    sell_fee_rate: float,
    slip_rate: float,
    explanations: Dict[str, Dict[str, Any]],
    collect_details: bool = True,
) -> Dict[str, Any]:
    """Run one causal Open[t+1] simulation pass under given fee & slippage rates."""
    first_open = float(prices.loc[0, "open"])
    bench_fill = first_open * (1.0 + slip_rate)
    bench_gross = cfg.initial_capital / (1.0 + buy_fee_rate)
    bench_shares = bench_gross / bench_fill if bench_fill > 0 else 0.0

    cash = float(cfg.initial_capital)
    shares = 0.0
    pending_action: Optional[str] = None
    pending_signal_meta: Optional[Dict[str, Any]] = None
    entry_cost_basis = 0.0
    total_fees_paid = 0.0
    total_slippage_cost = 0.0
    days_invested = 0

    closed_trade_pnls: List[float] = []
    trades: List[Dict[str, Any]] = []
    series: List[Dict[str, Any]] = []
    anomalies: List[Dict[str, Any]] = []

    last_sma_fast = 0.0
    last_sma_slow = 0.0
    final_strat_equity = float(cfg.initial_capital)
    final_bench_equity = float(cfg.initial_capital)

    for _, bar in prices.iterrows():
        t_date = str(bar["trade_date"])[:10]
        open_p = float(bar["open"])
        close_p = float(bar["close"])
        action_executed: Optional[str] = None

        # Step 1: Execute pending signal queued at Close[t-1] strictly at Open[t].
        if pending_action == "BUY" and shares == 0.0:
            fill_price = open_p * (1.0 + slip_rate)
            gross_notional = cash / (1.0 + buy_fee_rate)
            fee = cash - gross_notional
            shares = gross_notional / fill_price
            slip_cost = (fill_price - open_p) * shares
            entry_cost_basis = cash
            cash = 0.0
            total_fees_paid += fee
            total_slippage_cost += slip_cost
            action_executed = "BUY"
            if collect_details:
                pit_audit = _build_pit_audit(
                    symbol,
                    pending_signal_meta or {"signal_date": t_date, "signal_sma_fast": last_sma_fast, "signal_threshold": cfg.buy_threshold},
                    execution_date=t_date,
                    open_p=open_p,
                    fill_price=fill_price,
                )
                trades.append(
                    {
                        "trade_date": t_date,
                        "action": "BUY",
                        "fill_price": round(fill_price, 4),
                        "shares": round(shares, 6),
                        "fee_paid": round(fee, 4),
                        "return_pct": None,
                        "pnl": None,
                        "pit_audit": pit_audit,
                    }
                )
        elif pending_action == "SELL" and shares > 0.0:
            fill_price = open_p * (1.0 - slip_rate)
            gross_proceeds = shares * fill_price
            fee = gross_proceeds * sell_fee_rate
            net_proceeds = gross_proceeds - fee
            slip_cost = (open_p - fill_price) * shares
            pnl = net_proceeds - entry_cost_basis
            ret_pct = (pnl / entry_cost_basis) * 100.0 if entry_cost_basis > 0 else 0.0
            cash = net_proceeds
            sold_shares = shares
            shares = 0.0
            entry_cost_basis = 0.0
            total_fees_paid += fee
            total_slippage_cost += slip_cost
            closed_trade_pnls.append(pnl)
            action_executed = "SELL"
            if collect_details:
                pit_audit = _build_pit_audit(
                    symbol,
                    pending_signal_meta or {"signal_date": t_date, "signal_sma_fast": last_sma_fast, "signal_threshold": cfg.sell_threshold},
                    execution_date=t_date,
                    open_p=open_p,
                    fill_price=fill_price,
                )
                trades.append(
                    {
                        "trade_date": t_date,
                        "action": "SELL",
                        "fill_price": round(fill_price, 4),
                        "shares": round(sold_shares, 6),
                        "fee_paid": round(fee, 4),
                        "return_pct": round(ret_pct, 4),
                        "pnl": round(pnl, 2),
                        "pit_audit": pit_audit,
                    }
                )
        pending_action = None
        pending_signal_meta = None

        if shares > 0.0:
            days_invested += 1

        # Step 2: Mark-to-market at Close[t].
        strategy_equity = cash + shares * close_p
        benchmark_equity = bench_shares * close_p
        final_strat_equity = strategy_equity
        final_bench_equity = benchmark_equity

        # Step 3: Evaluate bar t sentiment to queue signal for Open[t+1].
        sent_row = sent_map.get(t_date)
        if sent_row is not None:
            daily_score = float(sent_row["daily_score"])
            sma_fast = float(sent_row["sma_fast"])
            sma_slow = float(sent_row["sma_slow"])
            delta_1d = float(sent_row["delta_1d"])
            article_count = int(sent_row["article_count"])
            last_sma_fast = sma_fast
            last_sma_slow = sma_slow

            buy_ok = sma_fast >= cfg.buy_threshold and (
                not cfg.use_crossover_confirm or sma_fast > sma_slow
            )
            sell_ok = sma_fast <= cfg.sell_threshold and (
                not cfg.use_crossover_confirm or sma_fast < sma_slow
            )
            if shares == 0.0 and buy_ok:
                pending_action = "BUY"
                pending_signal_meta = {
                    "signal_date": t_date,
                    "signal_sma_fast": round(sma_fast, 4),
                    "signal_threshold": round(cfg.buy_threshold, 4),
                    "trigger_art": articles_by_date.get(t_date),
                }
            elif shares > 0.0 and sell_ok:
                pending_action = "SELL"
                pending_signal_meta = {
                    "signal_date": t_date,
                    "signal_sma_fast": round(sma_fast, 4),
                    "signal_threshold": round(cfg.sell_threshold, 4),
                    "trigger_art": articles_by_date.get(t_date),
                }

            if collect_details and abs(delta_1d) >= cfg.anomaly_delta_threshold:
                cached = explanations.get(t_date)
                anomalies.append(
                    {
                        "trade_date": t_date,
                        "daily_score": round(daily_score, 4),
                        "delta_score": round(delta_1d, 4),
                        "article_count": article_count,
                        "summary_text": cached["summary_text"] if cached else None,
                        "confidence_label": cached["confidence_label"] if cached else None,
                        "llm_model": cached["llm_model"] if cached else None,
                    }
                )
        else:
            daily_score = 0.0
            sma_fast = last_sma_fast
            sma_slow = last_sma_slow
            delta_1d = 0.0
            article_count = 0

        if collect_details:
            series.append(
                {
                    "trade_date": t_date,
                    "open": round(open_p, 4),
                    "high": round(float(bar["high"]), 4),
                    "low": round(float(bar["low"]), 4),
                    "close": round(close_p, 4),
                    "volume": int(bar["volume"]),
                    "strategy_equity": round(strategy_equity, 2),
                    "benchmark_equity": round(benchmark_equity, 2),
                    "daily_score": round(daily_score, 4),
                    "sma_fast": round(sma_fast, 4),
                    "sma_slow": round(sma_slow, 4),
                    "delta_1d": round(delta_1d, 4),
                    "article_count": article_count,
                    "position_active": shares > 0.0,
                    "signal_executed": action_executed,
                }
            )

    return {
        "final_strat_equity": final_strat_equity,
        "final_bench_equity": final_bench_equity,
        "total_fees_paid": total_fees_paid,
        "total_slippage_cost": total_slippage_cost,
        "days_invested": days_invested,
        "closed_trade_pnls": closed_trade_pnls,
        "trades": trades,
        "series": series,
        "anomalies": anomalies,
    }


def run_backtest(
    ticker: str,
    prices_df: pd.DataFrame,
    scored_articles_df: pd.DataFrame,
    config: Optional[BacktestConfig] = None,
    cached_explanations: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Execute a strictly causal Open[t+1] sentiment backtest over cached prices and news."""
    cfg = config or BacktestConfig()
    symbol = ticker.upper().strip()

    if prices_df is None or prices_df.empty:
        raise ValueError(f"No cached price bars available for {symbol}.")

    preset_key = cfg.friction_preset if cfg.friction_preset in FRICTION_PRESETS else "us_retail"
    preset = dict(FRICTION_PRESETS[preset_key])
    effective_slippage_bps = (
        float(cfg.custom_slippage_bps)
        if cfg.custom_slippage_bps is not None
        else float(preset["slippage_bps"])
    )
    preset["effective_slippage_bps"] = effective_slippage_bps

    buy_fee_rate = float(preset["buy_fee_bps"]) / 10_000.0
    sell_fee_rate = float(preset["sell_fee_bps"]) / 10_000.0
    slip_rate = effective_slippage_bps / 10_000.0

    prices = prices_df.sort_values("trade_date").reset_index(drop=True).copy()
    daily_sent = aggregate_daily_sentiment(
        scored_articles_df,
        mode=cfg.aggregation_mode,
        min_articles=cfg.min_articles,
        fast_window=cfg.fast_window,
        slow_window=cfg.slow_window,
    )
    sent_map: Dict[str, Dict[str, Any]] = {
        str(row["trade_date"])[:10]: row.to_dict()
        for _, row in daily_sent.iterrows()
    }
    articles_by_date = _index_trigger_articles(scored_articles_df)
    explanations = cached_explanations or {}

    net_pass = _simulate_execution_pass(
        symbol=symbol,
        prices=prices,
        sent_map=sent_map,
        articles_by_date=articles_by_date,
        cfg=cfg,
        buy_fee_rate=buy_fee_rate,
        sell_fee_rate=sell_fee_rate,
        slip_rate=slip_rate,
        explanations=explanations,
        collect_details=True,
    )

    if buy_fee_rate == 0.0 and sell_fee_rate == 0.0 and slip_rate == 0.0:
        gross_final = net_pass["final_strat_equity"]
    else:
        gross_pass = _simulate_execution_pass(
            symbol=symbol,
            prices=prices,
            sent_map=sent_map,
            articles_by_date=articles_by_date,
            cfg=cfg,
            buy_fee_rate=0.0,
            sell_fee_rate=0.0,
            slip_rate=0.0,
            explanations=explanations,
            collect_details=False,
        )
        gross_final = gross_pass["final_strat_equity"]

    if buy_fee_rate == 0.0 and sell_fee_rate == 0.0:
        after_slip_final = net_pass["final_strat_equity"]
    elif slip_rate == 0.0:
        after_slip_final = gross_final
    else:
        after_slip_pass = _simulate_execution_pass(
            symbol=symbol,
            prices=prices,
            sent_map=sent_map,
            articles_by_date=articles_by_date,
            cfg=cfg,
            buy_fee_rate=0.0,
            sell_fee_rate=0.0,
            slip_rate=slip_rate,
            explanations=explanations,
            collect_details=False,
        )
        after_slip_final = after_slip_pass["final_strat_equity"]

    series = net_pass["series"]
    trades = net_pass["trades"]
    anomalies = net_pass["anomalies"]
    closed_trade_pnls = net_pass["closed_trade_pnls"]
    total_fees_paid = net_pass["total_fees_paid"]
    total_slippage_cost = net_pass["total_slippage_cost"]
    days_invested = net_pass["days_invested"]

    strat_eq_list = [p["strategy_equity"] for p in series]
    bench_eq_list = [p["benchmark_equity"] for p in series]

    final_strat = net_pass["final_strat_equity"]
    final_bench = net_pass["final_bench_equity"]

    gross_ret_raw = (gross_final / cfg.initial_capital - 1.0) * 100.0
    after_slip_ret_raw = (after_slip_final / cfg.initial_capital - 1.0) * 100.0
    strat_ret_raw = (final_strat / cfg.initial_capital - 1.0) * 100.0
    bench_ret_raw = (final_bench / cfg.initial_capital - 1.0) * 100.0

    strat_ret_pct = round(strat_ret_raw, 2)
    bench_ret_pct = round(bench_ret_raw, 2)
    alpha_pct = strat_ret_raw - bench_ret_raw

    alpha_erosion = {
        "gross_return_pct": round(gross_ret_raw, 4),
        "after_slippage_return_pct": round(after_slip_ret_raw, 4),
        "net_return_pct": round(strat_ret_raw, 4),
        "slippage_drag_pct": round(after_slip_ret_raw - gross_ret_raw, 4),
        "tax_fee_drag_pct": round(strat_ret_raw - after_slip_ret_raw, 4),
        "total_drag_pct": round(strat_ret_raw - gross_ret_raw, 4),
        "benchmark_net_return_pct": round(bench_ret_raw, 4),
        "total_fees_paid": round(total_fees_paid, 2),
        "total_slippage_cost": round(total_slippage_cost, 2),
        "friction_label": str(preset["label"]),
    }

    closed_trades = len(closed_trade_pnls)
    wins = [p for p in closed_trade_pnls if p > 0]
    losses = [p for p in closed_trade_pnls if p < 0]
    win_rate_pct = (len(wins) / closed_trades) * 100.0 if closed_trades > 0 else 0.0
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    profit_factor: Optional[float] = (
        round(gross_profit / gross_loss, 4) if gross_loss > 1e-9 else None
    )

    exposure_pct = (days_invested / len(series)) * 100.0 if series else 0.0
    sharpe_ratio = _compute_sharpe(strat_eq_list, cfg.risk_free_rate_annual)
    max_dd_pct = _compute_max_drawdown_pct(strat_eq_list)
    bench_max_dd_pct = _compute_max_drawdown_pct(bench_eq_list)

    if len(series) >= 2:
        split_idx = max(1, min(len(series) - 1, int(round(len(series) * cfg.train_split_pct))))
        split_date = series[split_idx]["trade_date"]
        anchor_eq = strat_eq_list[split_idx - 1]
        in_sample_ret = (anchor_eq / cfg.initial_capital - 1.0) * 100.0
        out_of_sample_ret = (
            (final_strat / anchor_eq - 1.0) * 100.0 if anchor_eq > 0 else 0.0
        )
    else:
        split_date = series[0]["trade_date"]
        in_sample_ret = strat_ret_raw
        out_of_sample_ret = 0.0

    anomalies_sorted = sorted(anomalies, key=lambda x: x["trade_date"], reverse=True)
    sources = prices["source"].dropna().unique().tolist() if "source" in prices.columns else []
    data_source = "demo_seed" if "demo_seed" in sources else (sources[0] if sources else "sqlite")

    metrics = {
        "strategy_return_pct": strat_ret_pct,
        "benchmark_return_pct": bench_ret_pct,
        "alpha_vs_benchmark_pct": round(alpha_pct, 2),
        "sharpe_ratio": round(sharpe_ratio, 3),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "benchmark_max_drawdown_pct": round(bench_max_dd_pct, 2),
        "closed_trades": closed_trades,
        "win_rate_pct": round(win_rate_pct, 2),
        "profit_factor": profit_factor,
        "exposure_pct": round(exposure_pct, 2),
        "total_fees_paid": round(total_fees_paid, 2),
        "low_sample_warning": closed_trades < 15,
        "split_date": split_date,
        "in_sample_return_pct": round(in_sample_ret, 2),
        "out_of_sample_return_pct": round(out_of_sample_ret, 2),
    }

    return {
        "run_id": str(uuid.uuid4()),
        "ticker": symbol,
        "exchange_tz": str(prices.loc[0, "exchange_tz"]) if "exchange_tz" in prices.columns else "America/New_York",
        "data_source": data_source,
        "start_date": series[0]["trade_date"],
        "end_date": series[-1]["trade_date"],
        "params": asdict(cfg),
        "friction_profile": preset,
        "alpha_erosion": alpha_erosion,
        **metrics,
        "series": series,
        "trades": trades,
        "anomalies": anomalies_sorted,
    }
