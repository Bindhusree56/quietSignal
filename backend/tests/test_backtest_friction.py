"""Tests for Next-Open execution, friction presets, and low-sample statistical warning."""

from __future__ import annotations

import math

import pandas as pd

from app.backtest.engine import BacktestConfig, run_backtest


def _sample_prices_and_scores() -> tuple[pd.DataFrame, pd.DataFrame]:
    prices = pd.DataFrame(
        [
            {"trade_date": "2026-06-01", "open": 100.0, "high": 102.0, "low": 99.0, "close": 101.0, "volume": 1000, "exchange_tz": "Asia/Kolkata", "source": "test"},
            {"trade_date": "2026-06-02", "open": 105.0, "high": 108.0, "low": 104.0, "close": 107.0, "volume": 1000, "exchange_tz": "Asia/Kolkata", "source": "test"},
            {"trade_date": "2026-06-03", "open": 110.0, "high": 112.0, "low": 109.0, "close": 111.0, "volume": 1000, "exchange_tz": "Asia/Kolkata", "source": "test"},
            {"trade_date": "2026-06-04", "open": 115.0, "high": 116.0, "low": 113.0, "close": 114.0, "volume": 1000, "exchange_tz": "Asia/Kolkata", "source": "test"},
        ]
    )
    # Bullish signal at Close of 2026-06-01 -> must fill at Open[2026-06-02] (105.0), NEVER Close[2026-06-01] (101.0).
    # Bearish signal at Close of 2026-06-02 -> must fill at Open[2026-06-03] (110.0), NEVER Close[2026-06-02] (107.0).
    scored = pd.DataFrame(
        [
            {"effective_trade_date": "2026-06-01", "net_score": 0.80, "p_positive": 0.85, "p_negative": 0.05, "p_neutral": 0.10},
            {"effective_trade_date": "2026-06-02", "net_score": -0.90, "p_positive": 0.03, "p_negative": 0.93, "p_neutral": 0.04},
        ]
    )
    return prices, scored


def test_next_open_execution_and_zero_friction_vs_nse_stt() -> None:
    prices, scored = _sample_prices_and_scores()

    zero_res = run_backtest(
        "TCS.NS",
        prices,
        scored,
        BacktestConfig(
            initial_capital=100_000.0,
            buy_threshold=0.35,
            sell_threshold=-0.25,
            fast_window=1,
            slow_window=2,
            friction_preset="zero_friction",
        ),
    )
    nse_res = run_backtest(
        "TCS.NS",
        prices,
        scored,
        BacktestConfig(
            initial_capital=100_000.0,
            buy_threshold=0.35,
            sell_threshold=-0.25,
            fast_window=1,
            slow_window=2,
            friction_preset="india_nse_delivery",
        ),
    )

    # Strictly fills at Open[t+1]
    assert len(zero_res["trades"]) == 2
    assert zero_res["trades"][0]["trade_date"] == "2026-06-02"
    assert zero_res["trades"][0]["fill_price"] == 105.0
    assert zero_res["trades"][1]["trade_date"] == "2026-06-03"
    assert zero_res["trades"][1]["fill_price"] == 110.0

    # India NSE STT (10.5 bps buy + 10.3 bps sell + 5 bps slippage/side) strictly lowers return
    assert nse_res["strategy_return_pct"] < zero_res["strategy_return_pct"]
    assert nse_res["total_fees_paid"] > 200.0
    assert math.isclose(nse_res["trades"][0]["fill_price"], 105.0 * 1.0005, rel_tol=1e-4)
    assert math.isclose(nse_res["trades"][1]["fill_price"], 110.0 * 0.9995, rel_tol=1e-4)


def test_low_sample_warning_triggered_under_15_closed_trades() -> None:
    prices, scored = _sample_prices_and_scores()
    res = run_backtest("TCS.NS", prices, scored, BacktestConfig(fast_window=1, slow_window=2))
    assert res["closed_trades"] == 1
    assert res["low_sample_warning"] is True
