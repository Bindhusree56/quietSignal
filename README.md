# QuietSignal

**Automated Sentiment Backtesting & Explainability Engine** for US (`America/New_York`) and India NSE (`Asia/Kolkata`) equities.

**Live Deployment:** https://quietsignal.onrender.com

---

## Why QuietSignal Exists

Most retail sentiment dashboards look impressive on a slide deck and quietly leak future information into past trades. **QuietSignal** was built to keep sentiment backtesting honest, auditable, and calm:

- **Zero Look-Ahead Bias (Point-in-Time Alignment):** Every news headline is stored in UTC, converted to the stock's exchange timezone (`16:00` ET for US equities, `15:30` IST for India NSE), and rolled forward to the next valid trading session whenever published at or after the closing bell.
- **Next-Open Execution (`Open[t+1]`):** Signals evaluated at the close of bar `t` execute exclusively at `Open[t+1]` with adverse slippage applied—never at `Close[t]`.
- **Alpha Erosion Waterfall:** Shows the exact step-by-step gap between theoretical `Gross Return`, `Slippage Drag`, `Taxes & Fees` (including India NSE delivery STT of ~`0.105%` buy + `0.103%` sell), and `Realistic Net Return`.
- **Interactive Zero Look-Ahead Proof:** Click any `▲ BUY` / `▼ EXIT` chart marker or the **Audit** button in the trade table to inspect a 3-step verification timeline (`News Published → Market Cutoff & Signal → Executed at Open[t+1]`).
- **48-Hour Syndication Deduplication:** Clusters near-duplicate wire headlines per ticker within a rolling 48-hour window using normalized SHA-256 hashes and token-Jaccard similarity (`>= 0.72`).
- **FinBERT Scoring & Grounded Explainability:** Runs `ProsusAI/finbert` with 512-token sliding-window chunking (`stride=128`) or a deterministic offline lexicon fallback (`mock-lexicon@v1`), plus prompt-injection-hardened anomaly explanations (`<UNTRUSTED_HEADLINES>` boundary tags, cited ID validation, SQLite caching, and `extractive-fallback@v1`).
- **Offline-First Design:** Ships with a deterministic 252-day dataset seeder (`AAPL`, `NVDA`, `TSLA`, `TCS.NS`, `RELIANCE.NS`) backed by SQLite WAL mode so every backtest, chart, and explanation works with zero external API keys.

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| **Frontend** | React 18, TypeScript, Vite, TradingView `lightweight-charts` v5, `lucide-react` |
| **Backend** | FastAPI, Pydantic v2, `uvicorn`, SQLite (WAL mode), `pandas`, `numpy` |
| **Market & News Feeds** | `yfinance`, Google News RSS (`feedparser`), optional Finnhub & Alpaca adapters |
| **NLP & Explainability** | Lazy `ProsusAI/finbert` (`torch`/`transformers` optional) + `mock-lexicon@v1`, OpenAI / Gemini REST + extractive fallback |
| **Testing** | `pytest` (18 unit & FastAPI integration tests) |

---

## Repository Structure

```text
├── app/                     # Root Python package shim for `uvicorn app.main:app`
├── backend/
│   ├── app/
│   │   ├── backtest/        # Causal Open[t+1] simulator, friction models, alpha erosion, PIT audit
│   │   ├── db/              # SQLite WAL schema & repository helpers
│   │   ├── explain/         # Prompt-injection-safe anomaly summarizer & cache
│   │   ├── ingestion/       # yfinance, Finnhub/Alpaca/RSS providers, 48h dedup, PIT mapper
│   │   ├── middleware/      # X-Request-ID logging & structured JSON error handlers
│   │   ├── nlp/             # FinBERT 512-token chunker & daily sentiment aggregator
│   │   ├── config.py        # pydantic-settings configuration
│   │   ├── main.py          # FastAPI routes + static SPA serving
│   │   └── schemas.py       # Strict Pydantic v2 API contracts
│   ├── scripts/seed_demo.py # Deterministic 1-year US & NSE demo data seeder
│   ├── tests/               # Pytest suites (PIT, dedup, FinBERT, friction, safety, API)
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── api/             # Typed REST client
│       ├── components/      # CommandStrip, KpiStrip, AlphaErosionWaterfall, DualChart,
│       │                    # TradeTableFallback, TradeAuditPopover, ExplainabilityTimeline,
│       │                    # ExplainabilityDrawer, StrategyInspector, StatusBanner
│       ├── styles/          # Light (#F8FAFC) & Dark (#0B0F17) design tokens
│       └── types/           # TypeScript API interfaces
├── .env.example
└── requirements.txt         # Root pip entrypoint referencing backend/requirements.txt
```

---

## Local Development

### 1. Backend Setup & Offline Seed
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Seed 252 trading days of offline US & India NSE demo data
python scripts/seed_demo.py

# Start FastAPI server (port 8000)
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend Setup
```bash
cd frontend
npm install
npm run dev -- --port 5173
```
Open **`http://localhost:5173`** in your browser.

### 3. Tests & Production Build
```bash
# Run all 18 backend tests
backend/.venv/bin/pytest backend/tests -v

# Type-check & build the frontend bundle
cd frontend && npm run build
```

---

## Deployment (Render Single-Service)

QuietSignal serves both the API (`/api/*`) and the built React dashboard (`/`) from FastAPI when `frontend/dist` is present, and automatically seeds offline demo data on first boot if SQLite is empty.

- **Root Directory:** *(leave blank)*
- **Build Command:**
  ```bash
  pip install -r requirements.txt && cd frontend && npm install && npm run build
  ```
- **Start Command:**
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port $PORT
  ```

See [`.env.example`](.env.example) for optional environment variables (`QUIETSIGNAL_FINBERT_MODE`, `QUIETSIGNAL_LLM_PROVIDER`, `QUIETSIGNAL_LLM_API_KEY`, `FINNHUB_API_KEY`, `ALPACA_API_KEY`, `QUIETSIGNAL_CORS_ORIGINS`).

---

## Disclaimer

Research and educational use only. Past simulated performance does not predict future returns. Sentiment shifts reflect headline correlation and do not prove price causation. Curated large-cap tickers carry survivorship and selection bias.
