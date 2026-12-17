---
name: verify-engine
description: End-to-end verification runbook for QuietSignal covering demo seeding, pytest suite, Vite production build, FastAPI smoke tests, and visual browser checks.
---

# Verify QuietSignal Engine

Follow these steps whenever verifying changes across the QuietSignal backend or frontend:

1. **Seed Deterministic Offline Database:**
   ```bash
   backend/.venv/bin/python backend/scripts/seed_demo.py
   ```
   Confirm `AAPL`, `NVDA`, `TSLA`, `TCS.NS`, and `RELIANCE.NS` are seeded in SQLite (`backend/data/quietsignal.sqlite3`).

2. **Run Backend Test Suite:**
   ```bash
   backend/.venv/bin/pytest backend/tests -v
   ```
   Verify all tests pass (`test_pit_alignment.py`, `test_dedup.py`, `test_finbert_chunking.py`, `test_backtest_friction.py`, `test_explain_safety.py`, `test_api.py`).

3. **Build Frontend Bundle:**
   ```bash
   cd frontend && npm run build
   ```
   Confirm zero TypeScript (`tsc`) or Vite bundling errors.

4. **Smoke-Test Live FastAPI Endpoints:**
   Start the backend (`uvicorn app.main:app --port 8000`) and run:
   ```bash
   curl -sf http://localhost:8000/api/health
   curl -sf http://localhost:8000/api/tickers
   curl -sf -X POST http://localhost:8000/api/backtest -H "Content-Type: application/json" -d '{"ticker":"AAPL","window":"1Y"}'
   curl -sf -X POST http://localhost:8000/api/explain -H "Content-Type: application/json" -d '{"ticker":"AAPL","trade_date":"2026-06-15","daily_score":0.5,"delta_score":0.6}'
   ```

5. **Visual & Accessibility Browser Inspection:**
   Open `http://localhost:5173` in the browser subagent and verify:
   - **Dark Mode (`Obsidian Slate & Mineral Mist`)**: zero neon colors, crisp hairline cards, no clipped chart labels.
   - **India NSE Friction Auto-Switch**: select `TCS.NS` and verify the friction preset switches to `India NSE STT (0.1%)`.
   - **Explainability Drawer**: click an anomaly row in the timeline, verify `role="dialog"` opens with FinBERT probability bars, source headlines, and `Correlation ≠ Causation` note.
   - **Table View**: switch from `Chart View` to `Table View` and confirm semantic `<table>` renders cleanly.
   - **Light Mode (`Mineral Paper & Deep Slate-Teal`)**: toggle theme and verify chart & drawer re-theme cleanly.
   - **Strategy Inspector**: expand parameters, modify a threshold, click `Apply & Rerun Backtest`, and confirm KPIs update.
