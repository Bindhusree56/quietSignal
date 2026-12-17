"""Deterministic offline demo seeder for QuietSignal (US + India NSE equities)."""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, time as dtime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db import database  # noqa: E402
from app.ingestion.pipeline import (  # noqa: E402
    deduplicate_articles,
    get_exchange_tz,
    map_to_effective_trade_date,
)
from app.nlp.finbert_engine import FinBERTEngine  # noqa: E402

DEMO_TICKERS: Dict[str, Dict[str, Any]] = {
    "AAPL": {
        "company": "Apple",
        "start_price": 205.0,
        "volatility": 0.015,
        "drift": 0.0005,
        "domain_pool": ["reuters.com", "bloomberg.com", "cnbc.com", "wsj.com"],
    },
    "NVDA": {
        "company": "NVIDIA",
        "start_price": 122.0,
        "volatility": 0.024,
        "drift": 0.0008,
        "domain_pool": ["reuters.com", "ft.com", "marketwatch.com", "bloomberg.com"],
    },
    "TSLA": {
        "company": "Tesla",
        "start_price": 248.0,
        "volatility": 0.028,
        "drift": 0.0003,
        "domain_pool": ["wsj.com", "reuters.com", "cnbc.com", "barrons.com"],
    },
    "TCS.NS": {
        "company": "TCS",
        "start_price": 3920.0,
        "volatility": 0.014,
        "drift": 0.0004,
        "domain_pool": ["economictimes.indiatimes.com", "livemint.com", "moneycontrol.com", "reuters.com"],
    },
    "RELIANCE.NS": {
        "company": "Reliance Industries",
        "start_price": 2860.0,
        "volatility": 0.016,
        "drift": 0.0005,
        "domain_pool": ["livemint.com", "business-standard.com", "economictimes.indiatimes.com", "reuters.com"],
    },
}

_BULL_TEMPLATES = [
    "{company} beats quarterly revenue outlook on strong margin expansion and raised guidance",
    "Analysts upgrade {company} to outperform after record enterprise demand surge",
    "{company} announces strategic AI partnership and buyback boost driving bullish momentum",
    "{company} wins major multi-year expansion deal as operating profit exceeds estimates",
    "{company} reports resilient cash flow growth and raises full-year margin forecast",
]

_BEAR_TEMPLATES = [
    "{company} warns of supply chain headwinds and cuts near-term delivery guidance",
    "Regulators launch antitrust probe into {company} pricing practices amid margin pressure",
    "{company} misses quarterly profit estimates as softer demand weighs on outlook",
    "Analysts downgrade {company} citing tariff risk and delayed product rollout",
    "{company} shares slump after unexpected executive departure and cost shortfall",
]

_NEUTRAL_TEMPLATES = [
    "{company} schedules annual shareholder briefing and quarterly filing release",
    "{company} publishes routine sustainability disclosure and board committee update",
    "Industry conference features {company} keynote on long-term infrastructure standards",
    "{company} completes scheduled debt refinancing with unchanged credit terms",
]


def _trading_weekdays(end_day: date, count: int = 252) -> List[date]:
    days: List[date] = []
    cursor = end_day
    while len(days) < count:
        if cursor.weekday() < 5:
            days.append(cursor)
        cursor -= timedelta(days=1)
    days.reverse()
    return days


def _generate_ticker_dataset(
    ticker: str,
    meta: Dict[str, Any],
    trading_days: List[date],
    rng: np.random.Generator,
) -> tuple[pd.DataFrame, List[Dict[str, Any]]]:
    n = len(trading_days)
    exchange_tz = get_exchange_tz(ticker)
    tz = ZoneInfo(exchange_tz)

    # Create deterministic sentiment regime waves so signals & anomalies form realistic clusters.
    regime_signal = np.zeros(n, dtype=float)
    wave_centers = [20, 52, 85, 118, 152, 188, 222]
    for idx, center in enumerate(wave_centers):
        sign = 1.0 if idx % 2 == 0 else -1.0
        for offset in range(-5, 6):
            pos = center + offset
            if 0 <= pos < n:
                regime_signal[pos] += sign * max(0.25, 1.0 - abs(offset) * 0.16)

    # Synthetic OHLCV mildly correlated with lagged regime + noise (still realistic & volatile).
    prices: List[Dict[str, Any]] = []
    price = float(meta["start_price"])
    for i, day in enumerate(trading_days):
        lag_bias = 0.004 * regime_signal[i - 1] if i > 0 else 0.0
        ret = float(meta["drift"]) + lag_bias + float(rng.normal(0.0, meta["volatility"]))
        gap = float(rng.normal(0.0, meta["volatility"] * 0.35))
        open_p = max(1.0, price * (1.0 + gap))
        close_p = max(1.0, open_p * (1.0 + ret))
        wick_up = abs(float(rng.normal(0.0, meta["volatility"] * 0.55)))
        wick_dn = abs(float(rng.normal(0.0, meta["volatility"] * 0.55)))
        high_p = max(open_p, close_p) * (1.0 + wick_up)
        low_p = min(open_p, close_p) * max(0.5, 1.0 - wick_dn)
        vol = int(rng.integers(1_800_000, 18_500_000))
        prices.append(
            {
                "trade_date": day.isoformat(),
                "open": round(open_p, 2),
                "high": round(high_p, 2),
                "low": round(low_p, 2),
                "close": round(close_p, 2),
                "volume": vol,
            }
        )
        price = close_p

    prices_df = pd.DataFrame(prices)
    valid_dates = prices_df["trade_date"].tolist()

    raw_articles: List[Dict[str, Any]] = []
    company = meta["company"]
    domains = meta["domain_pool"]

    for i, day in enumerate(trading_days):
        reg = regime_signal[i]
        is_spike = abs(reg) >= 0.75
        is_calm = abs(reg) < 0.15 and (i % 3 == 0)

        if not (is_spike or is_calm or i % 4 == 0):
            continue

        # Select headline tone & deliberate after-hours timestamp on every 3rd spike day.
        if reg >= 0.45:
            pool = _BULL_TEMPLATES
            n_items = 2 if is_spike else 1
        elif reg <= -0.45:
            pool = _BEAR_TEMPLATES
            n_items = 2 if is_spike else 1
        else:
            pool = _NEUTRAL_TEMPLATES
            n_items = 1

        for j in range(n_items):
            tmpl = pool[(i + j) % len(pool)]
            title = tmpl.format(company=company)
            # Include Q-tag so distinct regime waves remain distinct canonical clusters across months.
            quarter_label = f"Q{((day.month - 1) // 3) + 1} {day.year}"
            full_title = f"{title} ({quarter_label} #{(i % 7) + 1})"

            # Deliberate after-hours timestamps on select sessions to exercise PIT rollover.
            is_after_hours = (i % 5 == 0) and (j == 0)
            if is_after_hours:
                local_t = dtime(17, 15) if exchange_tz == "America/New_York" else dtime(16, 20)
            else:
                local_t = dtime(11, 20 + j * 15)

            local_dt = datetime.combine(day, local_t, tzinfo=tz)
            pub_utc = local_dt.astimezone(timezone.utc).isoformat()
            domain = domains[(i + j) % len(domains)]
            slug = ticker.lower().replace(".", "-")

            raw_articles.append(
                {
                    "ticker": ticker,
                    "published_at_utc": pub_utc,
                    "title": full_title,
                    "summary": f"{company} market desk briefing covering {quarter_label} developments.",
                    "url": f"https://{domain}/markets/{slug}/{day.isoformat()}-{j}",
                    "source_domain": domain,
                    "provider": "demo_seed",
                }
            )

            # Inject deliberate syndicated near-duplicate within 48h on major spike peaks.
            if is_spike and j == 0 and i % 2 == 0:
                dup_utc = (local_dt + timedelta(hours=3)).astimezone(timezone.utc).isoformat()
                dup_domain = domains[(i + 2) % len(domains)]
                raw_articles.append(
                    {
                        "ticker": ticker,
                        "published_at_utc": dup_utc,
                        "title": f"{full_title} - wire update",
                        "summary": f"Syndicated coverage of {company} {quarter_label} update.",
                        "url": f"https://{dup_domain}/wire/{slug}/{day.isoformat()}-dup",
                        "source_domain": dup_domain,
                        "provider": "demo_seed",
                    }
                )

    deduped = deduplicate_articles(raw_articles, ticker=ticker)
    for art in deduped:
        art["effective_trade_date"] = map_to_effective_trade_date(
            art["published_at_utc"], ticker, valid_dates
        )

    return prices_df, deduped


def seed_database(
    db_path: Optional[Path] = None,
    force_mock: bool = True,
    end_day: Optional[date] = None,
) -> Dict[str, Any]:
    """Seed SQLite with 1 year of deterministic US & India NSE demo prices, news, and scores."""
    database.init_db(db_path=db_path)
    anchor_day = end_day or date(2026, 12, 16)
    trading_days = _trading_weekdays(anchor_day, count=252)
    rng = np.random.default_rng(42)

    engine = FinBERTEngine(mode="mock" if force_mock else None)
    summary: Dict[str, Any] = {}

    for ticker, meta in DEMO_TICKERS.items():
        prices_df, articles = _generate_ticker_dataset(ticker, meta, trading_days, rng)
        exchange_tz = get_exchange_tz(ticker)

        database.delete_prices_by_source(ticker, "yfinance", db_path=db_path)
        prices_count = database.upsert_prices(
            ticker, prices_df, exchange_tz=exchange_tz, source="demo_seed", db_path=db_path
        )
        inserted_articles = database.upsert_articles_and_increment_syndication(
            ticker, articles, db_path=db_path
        )
        unscored = database.get_unscored_articles(ticker, db_path=db_path)
        scored_count = 0
        if unscored:
            score_rows = engine.score_articles(unscored)
            scored_count = database.upsert_sentiment_scores(score_rows, db_path=db_path)

        summary[ticker] = {
            "prices": prices_count,
            "articles_inserted": inserted_articles,
            "articles_scored": scored_count,
        }

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed QuietSignal SQLite database with offline demo data.")
    parser.add_argument(
        "--mock",
        action="store_true",
        default=True,
        help="Use deterministic mock-lexicon scorer (default: True for instant offline seed).",
    )
    parser.add_argument(
        "--live-finbert",
        action="store_true",
        help="Attempt live ProsusAI/finbert scoring instead of mock.",
    )
    args = parser.parse_args()
    use_mock = not args.live_finbert
    result = seed_database(force_mock=use_mock)
    print("Seeded QuietSignal demo database:")
    for sym, stats in result.items():
        print(f"  {sym}: prices={stats['prices']}, articles={stats['articles_inserted']}, scored={stats['articles_scored']}")


if __name__ == "__main__":
    main()
