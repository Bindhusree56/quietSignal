"""Tests for zero look-ahead Point-in-Time (PIT) exchange timezone alignment."""

from __future__ import annotations

from app.ingestion.pipeline import map_to_effective_trade_date


def test_us_pre_close_maps_same_day() -> None:
    # 2026-06-11 is Thursday in EDT (UTC-4). 15:55 ET = 19:55 UTC.
    valid_dates = ["2026-06-10", "2026-06-11", "2026-06-12", "2026-06-15"]
    eff = map_to_effective_trade_date("2026-06-11T19:55:00Z", "AAPL", valid_dates)
    assert eff == "2026-06-11"


def test_us_post_close_maps_next_trading_day() -> None:
    # 2026-06-11 16:05 ET = 20:05 UTC -> rolls to Friday 2026-06-12.
    valid_dates = ["2026-06-10", "2026-06-11", "2026-06-12", "2026-06-15"]
    eff = map_to_effective_trade_date("2026-06-11T20:05:00Z", "AAPL", valid_dates)
    assert eff == "2026-06-12"


def test_us_friday_evening_maps_to_monday() -> None:
    # 2026-06-12 (Friday) 18:00 ET = 22:00 UTC -> rolls to Monday 2026-06-15.
    valid_dates = ["2026-06-11", "2026-06-12", "2026-06-15", "2026-06-16"]
    eff = map_to_effective_trade_date("2026-06-12T22:00:00Z", "NVDA", valid_dates)
    assert eff == "2026-06-15"


def test_india_nse_pre_and_post_close_alignment() -> None:
    # IST is UTC+5:30.
    # 15:25 IST = 09:55 UTC -> same day.
    # 15:35 IST = 10:05 UTC -> next trading day.
    valid_dates = ["2026-06-11", "2026-06-12", "2026-06-15"]
    eff_same = map_to_effective_trade_date("2026-06-11T09:55:00Z", "TCS.NS", valid_dates)
    eff_next = map_to_effective_trade_date("2026-06-11T10:05:00Z", "TCS.NS", valid_dates)
    assert eff_same == "2026-06-11"
    assert eff_next == "2026-06-12"
