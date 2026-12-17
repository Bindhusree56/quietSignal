"""Tests for Alpha Erosion Waterfall and Zero Look-Ahead Proof PIT Audit features."""

from __future__ import annotations

import math
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from app.backtest.engine import BacktestConfig, run_backtest
from app.config import get_settings
from app.ingestion.pipeline import map_to_effective_trade_date
from app.main import app
from scripts.seed_demo import seed_database


def _fixture_prices_and_articles() -> tuple[pd.DataFrame, pd.DataFrame]:
    valid_dates = ["2026-06-08", "2026-06-09", "2026-06-10", "2026-06-11"]
    prices = pd.DataFrame(
        [
            {"trade_date": "2026-06-08", "open": 1000.0, "high": 1020.0, "low": 995.0, "close": 1010.0, "volume": 5000, "exchange_tz": "Asia/Kolkata", "source": "test"},
            {"trade_date": "2026-06-09", "open": 1020.0, "high": 1060.0, "low": 1015.0, "close": 1055.0, "volume": 6000, "exchange_tz": "Asia/Kolkata", "source": "test"},
            {"trade_date": "2026-06-10", "open": 1070.0, "high": 1090.0, "low": 1050.0, "close": 1080.0, "volume": 5500, "exchange_tz": "Asia/Kolkata", "source": "test"},
            {"trade_date": "2026-06-11", "open": 1090.0, "high": 1100.0, "low": 1075.0, "close": 1085.0, "volume": 4800, "exchange_tz": "Asia/Kolkata", "source": "test"},
        ]
    )

    # 15:35 IST on 2026-06-08 = 10:05 UTC -> after India NSE close (15:30 IST), rolls to 2026-06-09.
    after_hours_utc = "2026-06-08T10:05:00Z"
    eff_buy_date = map_to_effective_trade_date(after_hours_utc, "TCS.NS", valid_dates)
    assert eff_buy_date == "2026-06-09"

    # 11:00 IST on 2026-06-10 = 05:30 UTC -> intra-session on 2026-06-10.
    intra_utc = "2026-06-10T05:30:00Z"
    eff_sell_date = map_to_effective_trade_date(intra_utc, "TCS.NS", valid_dates)
    assert eff_sell_date == "2026-06-10"

    scored = pd.DataFrame(
        [
            {
                "id": 101,
                "ticker": "TCS.NS",
                "published_at_utc": after_hours_utc,
                "effective_trade_date": eff_buy_date,
                "title": "TCS wins multi-year European banking transformation deal",
                "net_score": 0.85,
                "p_positive": 0.88,
                "p_negative": 0.03,
                "p_neutral": 0.09,
            },
            {
                "id": 102,
                "ticker": "TCS.NS",
                "published_at_utc": intra_utc,
                "effective_trade_date": eff_sell_date,
                "title": "TCS faces margin pressure amid client discretionary cuts",
                "net_score": -0.82,
                "p_positive": 0.04,
                "p_negative": 0.86,
                "p_neutral": 0.10,
            },
        ]
    )
    return prices, scored


def test_alpha_erosion_monotonic_and_india_nse_stt_drag() -> None:
    prices, scored = _fixture_prices_and_articles()

    nse = run_backtest(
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
    zero = run_backtest(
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

    erosion = nse["alpha_erosion"]
    assert erosion["gross_return_pct"] >= erosion["after_slippage_return_pct"] >= erosion["net_return_pct"]
    assert erosion["slippage_drag_pct"] < 0
    assert erosion["tax_fee_drag_pct"] < 0
    assert erosion["total_slippage_cost"] > 0
    assert erosion["total_fees_paid"] > 200.0
    # 10.5 bps buy + ~10.3 bps sell on ~100k notional -> ~210+ currency fee (~0.21% drag)
    assert math.isclose(erosion["gross_return_pct"], zero["alpha_erosion"]["net_return_pct"], abs_tol=1e-4)
    assert zero["alpha_erosion"]["tax_fee_drag_pct"] == 0.0
    assert zero["alpha_erosion"]["slippage_drag_pct"] == 0.0


def test_pit_audit_and_after_hours_rollover_proof() -> None:
    prices, scored = _fixture_prices_and_articles()
    res = run_backtest(
        "TCS.NS",
        prices,
        scored,
        BacktestConfig(
            buy_threshold=0.35,
            sell_threshold=-0.25,
            fast_window=1,
            slow_window=2,
            friction_preset="india_nse_delivery",
        ),
    )

    assert len(res["trades"]) == 2
    buy_trade, sell_trade = res["trades"]

    for trade in res["trades"]:
        audit = trade["pit_audit"]
        assert audit["look_ahead_gap_verified"] is True
        assert audit["execution_date"] > audit["signal_date"]
        assert audit["exchange_close_cutoff"] == "15:30 Asia/Kolkata"

    assert buy_trade["pit_audit"]["trigger_headline_id"] == 101
    assert buy_trade["pit_audit"]["rolled_over_after_hours"] is True
    assert buy_trade["pit_audit"]["signal_date"] == "2026-06-09"
    assert buy_trade["pit_audit"]["execution_date"] == "2026-06-10"
    assert buy_trade["pit_audit"]["execution_open_price"] == 1070.0

    assert sell_trade["pit_audit"]["trigger_headline_id"] == 102
    assert sell_trade["pit_audit"]["rolled_over_after_hours"] is False
    assert sell_trade["pit_audit"]["signal_date"] == "2026-06-10"
    assert sell_trade["pit_audit"]["execution_date"] == "2026-06-11"


def test_us_after_hours_rollover_in_pit_audit() -> None:
    valid_dates = ["2026-06-11", "2026-06-12", "2026-06-15"]
    prices = pd.DataFrame(
        [
            {"trade_date": "2026-06-11", "open": 100.0, "high": 102.0, "low": 99.0, "close": 101.0, "volume": 1000, "exchange_tz": "America/New_York", "source": "test"},
            {"trade_date": "2026-06-12", "open": 103.0, "high": 105.0, "low": 102.0, "close": 104.0, "volume": 1000, "exchange_tz": "America/New_York", "source": "test"},
            {"trade_date": "2026-06-15", "open": 106.0, "high": 108.0, "low": 105.0, "close": 107.0, "volume": 1000, "exchange_tz": "America/New_York", "source": "test"},
        ]
    )
    # 16:05 EDT on 2026-06-11 = 20:05 UTC -> rolls to 2026-06-12, fills at Open[2026-06-15].
    pub_utc = "2026-06-11T20:05:00Z"
    eff = map_to_effective_trade_date(pub_utc, "AAPL", valid_dates)
    assert eff == "2026-06-12"

    scored = pd.DataFrame(
        [
            {
                "id": 201,
                "ticker": "AAPL",
                "published_at_utc": pub_utc,
                "effective_trade_date": eff,
                "title": "Apple launches next-gen silicon",
                "net_score": 0.90,
                "p_positive": 0.92,
                "p_negative": 0.02,
                "p_neutral": 0.06,
            }
        ]
    )
    res = run_backtest("AAPL", prices, scored, BacktestConfig(fast_window=1, slow_window=2))
    assert len(res["trades"]) == 1
    audit = res["trades"][0]["pit_audit"]
    assert audit["exchange_close_cutoff"] == "16:00 America/New_York"
    assert audit["rolled_over_after_hours"] is True
    assert audit["signal_date"] == "2026-06-12"
    assert audit["execution_date"] == "2026-06-15"
    assert audit["look_ahead_gap_verified"] is True


def test_backtest_endpoint_returns_alpha_erosion_and_pit_audit(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "unique_features.sqlite3"
    monkeypatch.setenv("QUIETSIGNAL_DB_PATH", str(db_file))
    monkeypatch.setenv("QUIETSIGNAL_FINBERT_MODE", "mock")
    get_settings.cache_clear()

    seed_database(db_path=db_file, force_mock=True)

    with TestClient(app) as client:
        resp = client.post(
            "/api/backtest",
            json={"ticker": "TCS.NS", "window": "1Y", "friction_preset": "india_nse_delivery"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "alpha_erosion" in data
        erosion = data["alpha_erosion"]
        assert erosion["gross_return_pct"] >= erosion["after_slippage_return_pct"] >= erosion["net_return_pct"]
        assert erosion["tax_fee_drag_pct"] < 0
        assert len(data["trades"]) > 0
        for tr in data["trades"]:
            assert tr["pit_audit"]["look_ahead_gap_verified"] is True
            assert tr["pit_audit"]["execution_date"] > tr["pit_audit"]["signal_date"]

    get_settings.cache_clear()
