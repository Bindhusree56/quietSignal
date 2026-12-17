"""Tests for FinBERT 512-token sliding-window chunking and aggregation modes."""

from __future__ import annotations

import math

import pandas as pd

from app.nlp.finbert_engine import FinBERTEngine, aggregate_daily_sentiment


def test_long_text_triggers_chunking_and_normalized_probs() -> None:
    engine = FinBERTEngine(mode="mock")
    # > 600 words exceeds MAX_TOKENS=512 and forces sliding-window chunking.
    long_text = " ".join(
        ["strong growth beat margin expansion record profit"] * 100
    )
    result = engine.score_text(long_text)
    assert result["was_chunked"] is True
    prob_sum = result["p_positive"] + result["p_negative"] + result["p_neutral"]
    assert math.isclose(prob_sum, 1.0, abs_tol=1e-4)
    assert result["net_score"] > 0.0


def test_intensity_weighted_resists_neutral_dilution() -> None:
    df = pd.DataFrame(
        [
            {"effective_trade_date": "2026-06-10", "net_score": 0.85, "p_positive": 0.90, "p_negative": 0.05, "p_neutral": 0.05},
            {"effective_trade_date": "2026-06-10", "net_score": 0.00, "p_positive": 0.05, "p_negative": 0.05, "p_neutral": 0.90},
            {"effective_trade_date": "2026-06-10", "net_score": 0.00, "p_positive": 0.05, "p_negative": 0.05, "p_neutral": 0.90},
        ]
    )
    simple = aggregate_daily_sentiment(df, mode="simple_mean")
    weighted = aggregate_daily_sentiment(df, mode="intensity_weighted")
    assert float(weighted.loc[0, "daily_score"]) > float(simple.loc[0, "daily_score"])
