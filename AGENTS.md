# QuietSignal — Automated Sentiment Backtesting & Explainability Engine

QuietSignal is an offline-first, point-in-time (PIT) quantitative sentiment backtesting and explainability platform designed for US (`America/New_York`) and India NSE (`Asia/Kolkata`) equities. It separates untrusted news ingestion, transformer sentiment scoring, causal next-open execution simulation, and LLM/extractive explainability into clean, auditable modules backed by SQLite (WAL mode) and a WCAG 2.2-accessible dichromatic React interface.

## System Architecture

```text
+-------------------------------------------------------------------------+
|                    Frontend (React 18 + Vite + TS)                      |
|  CommandStrip · StatusBanner · KpiStrip · DualChart (lightweight-charts)|
|  TradeTableFallback · ExplainabilityTimeline · ExplainabilityDrawer     |
+------------------------------------+------------------------------------+
                                     | HTTP / JSON (X-Request-ID)
                                     v
+-------------------------------------------------------------------------+
|                    FastAPI Backend (backend/app/main.py)                |
|  RequestContextMiddleware · Pydantic v2 Schemas · Global Error Handlers |
+--------+-----------------+-----------------+-----------------+----------+
         |                 |                 |                 |
         v                 v                 v                 v
+----------------+ +---------------+ +---------------+ +------------------+
| Ingestion &    | | FinBERT NLP   | | Causal        | | Explainability   |
| PIT Alignment  | | Engine        | | Backtester    | | Summarizer       |
| - yfinance     | | - 512 tok win | | - Open[t+1]   | | - <UNTRUSTED_..> |
| - Finnhub/RSS  | | - stride=128  | | - US/NSE STT  | | - ID validation  |
| - 48h Dedup    | | - Mock/Lazy   | | - Sharpe/DD   | | - Extractive FB  |
+--------+-------+ +-------+-------+ +-------+-------+ +--------+---------+
         |                 |                 |                  |
         +-----------------+--------+--------+------------------+
                                    |
                                    v
+-------------------------------------------------------------------------+
|               SQLite WAL Database (quietsignal.sqlite3)                 |
|  prices · news_articles · sentiment_scores · explainability_cache · runs|
+-------------------------------------------------------------------------+
```

## Local Development Commands

### 1. Backend Setup & Server
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Seed 1 year of offline US & India NSE demo data
python scripts/seed_demo.py

# Run FastAPI backend on port 8000
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend Setup & Server
```bash
cd frontend
npm install
npm run dev -- --port 5173
```

### 3. Automated Tests & Build
```bash
# Backend tests (from repository root or backend/)
backend/.venv/bin/pytest backend/tests -v

# Frontend TypeScript & Vite production build
cd frontend && npm run build
```

## Offline-First Guarantee

Running `python backend/scripts/seed_demo.py` deterministically seeds ~252 trading days (1 year) of realistic OHLCV bars, UTC-timestamped financial headlines (including after-hours rollovers, 48h syndicated duplicate pairs, and high-delta sentiment anomalies), and calibrated sentiment scores into SQLite for:
- **US Equities (`America/New_York`):** `AAPL`, `NVDA`, `TSLA`
- **India NSE Equities (`Asia/Kolkata`):** `TCS.NS`, `RELIANCE.NS`

The entire application—backtesting, KPI computation, chart rendering, explainability drawer, and table view—runs completely offline with zero external API keys or live internet access required.
