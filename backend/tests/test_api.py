"""End-to-end FastAPI TestClient verification against a seeded temporary SQLite DB."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from scripts.seed_demo import seed_database


def test_api_endpoints_with_seeded_temp_db(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "api_test.sqlite3"
    monkeypatch.setenv("QUIETSIGNAL_DB_PATH", str(db_file))
    monkeypatch.setenv("QUIETSIGNAL_FINBERT_MODE", "mock")
    monkeypatch.setenv("QUIETSIGNAL_LLM_PROVIDER", "fallback")
    get_settings.cache_clear()

    seed_database(db_path=db_file, force_mock=True)

    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert "X-Request-ID" in health.headers
        assert health.json()["db_ok"] is True

        tickers = client.get("/api/tickers")
        assert tickers.status_code == 200
        symbols = {t["ticker"] for t in tickers.json()["tickers"]}
        assert {"AAPL", "NVDA", "TSLA", "TCS.NS", "RELIANCE.NS"}.issubset(symbols)

        bt = client.post(
            "/api/backtest",
            json={"ticker": "TCS.NS", "window": "1Y", "friction_preset": "india_nse_delivery"},
        )
        assert bt.status_code == 200
        bt_data = bt.json()
        assert bt_data["ticker"] == "TCS.NS"
        assert bt_data["data_source"] == "demo_seed"
        assert bt_data["friction_profile"]["preset"] == "india_nse_delivery"
        assert len(bt_data["series"]) > 100
        assert len(bt_data["anomalies"]) > 0

        first_anomaly = bt_data["anomalies"][0]
        exp = client.post(
            "/api/explain",
            json={
                "ticker": "TCS.NS",
                "trade_date": first_anomaly["trade_date"],
                "daily_score": first_anomaly["daily_score"],
                "delta_score": first_anomaly["delta_score"],
            },
        )
        assert exp.status_code == 200
        exp_data = exp.json()
        assert exp_data["cached"] is False
        assert len(exp_data["articles"]) >= 1

        articles = client.get("/api/articles/TCS.NS?limit=10")
        assert articles.status_code == 200
        assert len(articles.json()["articles"]) >= 1

        # Structured 422 error payload check
        bad = client.post("/api/backtest", json={"ticker": "AAPL", "buy_threshold": 5.0})
        assert bad.status_code == 422
        assert bad.json()["error"]["code"] == "validation_error"

        # Inverted date range returns 422 cleanly without calling providers
        bad_dates = client.post(
            "/api/backtest",
            json={"ticker": "AAPL", "start_date": "2026-12-10", "end_date": "2026-01-01"},
        )
        assert bad_dates.status_code == 422
        assert bad_dates.json()["error"]["code"] == "validation_error"

        # Out-of-range slice for cached ticker returns 404 without wiping demo_seed
        empty_slice = client.post(
            "/api/backtest",
            json={"ticker": "AAPL", "start_date": "2020-01-01", "end_date": "2020-01-10"},
        )
        assert empty_slice.status_code == 404
        still_seeded = client.post("/api/backtest", json={"ticker": "AAPL", "window": "1Y"})
        assert still_seeded.status_code == 200
        assert still_seeded.json()["data_source"] == "demo_seed"

    get_settings.cache_clear()
