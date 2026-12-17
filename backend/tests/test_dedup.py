"""Tests for rolling 48-hour SHA-256 + Jaccard headline deduplication."""

from __future__ import annotations

from app.ingestion.pipeline import deduplicate_articles


def test_syndicated_near_duplicates_within_48h_collapse() -> None:
    articles = [
        {
            "published_at_utc": "2026-06-10T14:00:00Z",
            "title": "Apple beats quarterly revenue outlook on strong services demand",
            "source_domain": "reuters.com",
            "provider": "finnhub",
        },
        {
            "published_at_utc": "2026-06-11T02:00:00Z",
            "title": "Apple beats quarterly revenue outlook on strong services demand update",
            "source_domain": "yahoo.com",
            "provider": "finnhub",
        },
    ]
    deduped = deduplicate_articles(articles, ticker="AAPL", sim_threshold=0.72)
    assert len(deduped) == 1
    assert deduped[0]["syndication_count"] == 2


def test_same_headline_beyond_72h_or_distinct_headlines_remain_separate() -> None:
    articles = [
        {
            "published_at_utc": "2026-06-01T14:00:00Z",
            "title": "NVIDIA announces next generation AI cluster architecture",
            "source_domain": "reuters.com",
            "provider": "finnhub",
        },
        {
            "published_at_utc": "2026-06-05T14:00:00Z",
            "title": "NVIDIA announces next generation AI cluster architecture",
            "source_domain": "bloomberg.com",
            "provider": "finnhub",
        },
        {
            "published_at_utc": "2026-06-05T16:00:00Z",
            "title": "Regulators review semiconductor export licensing rules",
            "source_domain": "wsj.com",
            "provider": "finnhub",
        },
    ]
    deduped = deduplicate_articles(articles, ticker="NVDA", sim_threshold=0.72)
    assert len(deduped) == 3
    assert all(item["syndication_count"] == 1 for item in deduped)
