PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS prices (
    ticker          TEXT NOT NULL,
    trade_date      TEXT NOT NULL,          -- YYYY-MM-DD exchange local date
    open            REAL NOT NULL,
    high            REAL NOT NULL,
    low             REAL NOT NULL,
    close           REAL NOT NULL,
    volume          INTEGER NOT NULL,
    exchange_tz     TEXT NOT NULL,          -- America/New_York or Asia/Kolkata
    source          TEXT NOT NULL DEFAULT 'yfinance',
    PRIMARY KEY (ticker, trade_date)
);

CREATE TABLE IF NOT EXISTS news_articles (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker               TEXT NOT NULL,
    published_at_utc     TEXT NOT NULL,     -- ISO-8601 UTC
    effective_trade_date TEXT NOT NULL,     -- PIT session date eligible for t -> t+1
    title                TEXT NOT NULL,
    summary              TEXT,
    url                  TEXT,
    source_domain        TEXT,
    canonical_hash       TEXT NOT NULL,     -- SHA-256(ticker::normalized_title)
    syndication_count    INTEGER NOT NULL DEFAULT 1,
    provider             TEXT NOT NULL,
    UNIQUE (ticker, canonical_hash)
);

CREATE INDEX IF NOT EXISTS idx_news_ticker_effdate
    ON news_articles (ticker, effective_trade_date);

CREATE TABLE IF NOT EXISTS sentiment_scores (
    article_id      INTEGER PRIMARY KEY,
    model_version   TEXT NOT NULL,          -- e.g., ProsusAI/finbert@v1 or mock@v1
    p_positive      REAL NOT NULL,
    p_negative      REAL NOT NULL,
    p_neutral       REAL NOT NULL,
    net_score       REAL NOT NULL,          -- p_positive - p_negative
    confidence      REAL NOT NULL,          -- max(p_pos, p_neg, p_neu)
    was_chunked     INTEGER NOT NULL DEFAULT 0,
    scored_at_utc   TEXT NOT NULL,
    FOREIGN KEY (article_id) REFERENCES news_articles(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS explainability_cache (
    ticker               TEXT NOT NULL,
    trade_date           TEXT NOT NULL,
    headline_bundle_hash TEXT NOT NULL,
    delta_score          REAL NOT NULL,
    daily_score          REAL NOT NULL,
    summary_text         TEXT NOT NULL,
    key_drivers_json     TEXT NOT NULL,
    cited_article_ids    TEXT NOT NULL,
    confidence_label     TEXT NOT NULL,     -- high | medium | insufficient_evidence
    llm_model            TEXT NOT NULL,
    created_at_utc       TEXT NOT NULL,
    PRIMARY KEY (ticker, trade_date, headline_bundle_hash)
);

CREATE TABLE IF NOT EXISTS backtest_runs (
    run_id          TEXT PRIMARY KEY,
    ticker          TEXT NOT NULL,
    params_json     TEXT NOT NULL,
    metrics_json    TEXT NOT NULL,
    created_at_utc  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_runs_ticker_created
    ON backtest_runs (ticker, created_at_utc DESC);
