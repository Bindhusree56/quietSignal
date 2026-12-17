"""Point-in-time news alignment, 48h deduplication, and ingestion orchestration."""

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, time as dtime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
from zoneinfo import ZoneInfo

from app.config import get_settings
from app.db import database
from app.ingestion.providers import (
    AlpacaNewsProvider,
    FinnhubNewsProvider,
    GoogleRssNewsProvider,
    NewsProvider,
    NullDemoProvider,
    PriceProvider,
    YFinancePriceProvider,
)
from app.nlp.finbert_engine import FinBERTEngine

EXCHANGE_META: Dict[str, Dict[str, Any]] = {
    "US": {"tz": "America/New_York", "close": dtime(16, 0)},
    "IN": {"tz": "Asia/Kolkata", "close": dtime(15, 30)},
}

_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)
_WS_RE = re.compile(r"\s+")


def detect_market(ticker: str) -> str:
    """Return 'IN' for NSE/BSE symbols (.NS/.BO), else 'US'."""
    upper = ticker.upper().strip()
    if upper.endswith(".NS") or upper.endswith(".BO"):
        return "IN"
    return "US"


def get_exchange_tz(ticker: str) -> str:
    """Return IANA exchange timezone string for a ticker."""
    return str(EXCHANGE_META[detect_market(ticker)]["tz"])


def normalize_title(title: str) -> str:
    """Lowercase, strip punctuation, and collapse whitespace."""
    cleaned = _PUNCT_RE.sub(" ", title.lower())
    return _WS_RE.sub(" ", cleaned).strip()


def canonical_hash(ticker: str, title: str) -> str:
    """Compute SHA-256(ticker::normalized_title) canonical digest."""
    payload = f"{ticker.upper().strip()}::{normalize_title(title)}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def title_jaccard(a: str, b: str) -> float:
    """Token-set Jaccard similarity on normalized headline strings."""
    tokens_a = set(normalize_title(a).split())
    tokens_b = set(normalize_title(b).split())
    if not tokens_a and not tokens_b:
        return 1.0
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)


def _parse_utc(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def deduplicate_articles(
    articles: List[Dict[str, Any]],
    ticker: Optional[str] = None,
    sim_threshold: float = 0.72,
    window_hours: int = 48,
) -> List[Dict[str, Any]]:
    """Collapse syndicated/near-duplicate headlines within a rolling 48h window.

    Returns canonical articles with updated `syndication_count` and `canonical_hash`.
    """
    if not articles:
        return []

    ordered = sorted(articles, key=lambda item: _parse_utc(item["published_at_utc"]))
    window = timedelta(hours=window_hours)
    clusters: List[Dict[str, Any]] = []

    for raw in ordered:
        art = dict(raw)
        sym = (ticker or art.get("ticker") or "").upper().strip()
        art_dt = _parse_utc(art["published_at_utc"])
        art_hash = art.get("canonical_hash") or canonical_hash(sym, art["title"])
        art["canonical_hash"] = art_hash
        art_count = max(1, int(art.get("syndication_count", 1)))

        matched_cluster: Optional[Dict[str, Any]] = None
        for existing in reversed(clusters):
            existing_dt = existing["_parsed_dt"]
            if (art_dt - existing_dt) > window:
                break
            if art_hash == existing["canonical_hash"] or (
                title_jaccard(art["title"], existing["title"]) >= sim_threshold
            ):
                matched_cluster = existing
                break

        if matched_cluster is not None:
            matched_cluster["syndication_count"] = (
                int(matched_cluster.get("syndication_count", 1)) + art_count
            )
            if not matched_cluster.get("summary") and art.get("summary"):
                matched_cluster["summary"] = art["summary"]
        else:
            art["syndication_count"] = art_count
            art["_parsed_dt"] = art_dt
            clusters.append(art)

    for cluster in clusters:
        cluster.pop("_parsed_dt", None)
    return clusters


def map_to_effective_trade_date(
    published_at_utc: str,
    ticker: str,
    valid_trading_dates: Sequence[str],
) -> str:
    """Map UTC headline timestamp to the PIT-eligible exchange trading session date.

    News published AT OR AFTER exchange close (16:00 ET or 15:30 IST) rolls forward to
    the next calendar day, then snaps to the earliest session >= candidate date.
    """
    market = detect_market(ticker)
    meta = EXCHANGE_META[market]
    tz = ZoneInfo(meta["tz"])
    close_time: dtime = meta["close"]

    utc_dt = _parse_utc(published_at_utc)
    local_dt = utc_dt.astimezone(tz)
    candidate: date = local_dt.date()
    if local_dt.time() >= close_time:
        candidate = candidate + timedelta(days=1)

    candidate_str = candidate.isoformat()
    sorted_dates = sorted(str(d)[:10] for d in valid_trading_dates)
    for d in sorted_dates:
        if d >= candidate_str:
            return d

    # Fallback if headline falls after the latest cached price bar: advance off weekends.
    while candidate.weekday() >= 5:
        candidate = candidate + timedelta(days=1)
    return candidate.isoformat()


def _select_news_provider(provider_name: str) -> NewsProvider:
    settings = get_settings()
    choice = (provider_name or settings.quietsignal_news_provider or "auto").lower().strip()
    if choice == "demo":
        return NullDemoProvider()
    if choice == "finnhub":
        return FinnhubNewsProvider(settings.finnhub_api_key)
    if choice == "alpaca":
        return AlpacaNewsProvider(settings.alpaca_api_key, settings.alpaca_secret_key)
    if choice == "google_rss":
        return GoogleRssNewsProvider()

    # Auto mode: prefer configured API providers, otherwise Google News RSS.
    if settings.alpaca_api_key and settings.alpaca_secret_key:
        return AlpacaNewsProvider(settings.alpaca_api_key, settings.alpaca_secret_key)
    if settings.finnhub_api_key:
        return FinnhubNewsProvider(settings.finnhub_api_key)
    return GoogleRssNewsProvider()


def run_ingestion(
    ticker: str,
    start_date: str,
    end_date: str,
    provider_name: str = "auto",
    price_provider: Optional[PriceProvider] = None,
    news_provider: Optional[NewsProvider] = None,
    nlp_engine: Optional[FinBERTEngine] = None,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Fetch prices and news, deduplicate, PIT-align, score sentiment, and persist to SQLite."""
    symbol = ticker.upper().strip()
    exchange_tz = get_exchange_tz(symbol)
    warnings: List[str] = []

    p_provider = price_provider or YFinancePriceProvider()
    prices_upserted = 0
    if provider_name.lower().strip() == "demo" and price_provider is None:
        cached_existing = database.get_prices(symbol, db_path=db_path)
        if not cached_existing.empty:
            prices_df = cached_existing.iloc[0:0]
            price_warnings = []
        else:
            prices_df, price_warnings = p_provider.fetch_prices(symbol, start_date, end_date)
    else:
        prices_df, price_warnings = p_provider.fetch_prices(symbol, start_date, end_date)

    warnings.extend(price_warnings)

    if not prices_df.empty:
        # Prevent mixing synthetic demo_seed bars with live yfinance bars.
        database.delete_prices_by_source(symbol, "demo_seed", db_path=db_path)
        prices_upserted = database.upsert_prices(
            symbol, prices_df, exchange_tz=exchange_tz, source="yfinance", db_path=db_path
        )

    cached_prices = database.get_prices(symbol, db_path=db_path)
    valid_dates = cached_prices["trade_date"].tolist() if not cached_prices.empty else []

    n_provider = news_provider or _select_news_provider(provider_name)
    raw_articles, news_warnings = n_provider.fetch_news(symbol, start_date, end_date)
    warnings.extend(news_warnings)

    deduped = deduplicate_articles(raw_articles, ticker=symbol)
    for art in deduped:
        art["effective_trade_date"] = map_to_effective_trade_date(
            art["published_at_utc"], symbol, valid_dates
        )

    articles_deduped = database.upsert_articles_and_increment_syndication(
        symbol, deduped, db_path=db_path
    )

    unscored = database.get_unscored_articles(symbol, db_path=db_path)
    articles_scored = 0
    if unscored:
        engine = nlp_engine or FinBERTEngine()
        score_rows = engine.score_articles(unscored)
        articles_scored = database.upsert_sentiment_scores(score_rows, db_path=db_path)

    return {
        "ticker": symbol,
        "prices_upserted": prices_upserted,
        "articles_fetched": len(raw_articles),
        "articles_deduped": articles_deduped,
        "articles_scored": articles_scored,
        "warnings": warnings,
    }
