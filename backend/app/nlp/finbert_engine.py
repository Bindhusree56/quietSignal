"""FinBERT sentiment scorer with 512-token sliding-window chunking and mock fallback."""

from __future__ import annotations

import logging
import math
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from app.config import get_settings

logger = logging.getLogger(__name__)

MODEL_NAME = "ProsusAI/finbert"
MAX_TOKENS = 512
CHUNK_STRIDE = 128
MIN_CHUNK_TOKENS = 16

_WORD_RE = re.compile(r"[a-zA-Z0-9']+")

_POSITIVE_LEXICON: Dict[str, float] = {
    "beat": 1.3,
    "beats": 1.3,
    "surge": 1.4,
    "surges": 1.4,
    "surged": 1.4,
    "rally": 1.2,
    "rallies": 1.2,
    "growth": 1.1,
    "strong": 1.0,
    "record": 1.2,
    "upgrade": 1.3,
    "upgraded": 1.3,
    "outperform": 1.3,
    "profit": 1.0,
    "profits": 1.0,
    "profitable": 1.0,
    "expansion": 1.0,
    "win": 1.1,
    "wins": 1.1,
    "won": 1.1,
    "approved": 1.1,
    "approval": 1.1,
    "bullish": 1.4,
    "guidance": 0.6,
    "raised": 1.2,
    "raises": 1.2,
    "boost": 1.1,
    "boosts": 1.1,
    "accelerat": 1.0,
    "dividend": 0.9,
    "buyback": 1.0,
    "partnership": 0.9,
    "deal": 0.8,
    "momentum": 0.9,
    "exceeded": 1.3,
    "exceeds": 1.3,
    "margin": 0.5,
    "resilient": 0.9,
    "breakthrough": 1.2,
}

_NEGATIVE_LEXICON: Dict[str, float] = {
    "miss": 1.3,
    "misses": 1.3,
    "missed": 1.3,
    "drop": 1.2,
    "drops": 1.2,
    "dropped": 1.2,
    "decline": 1.2,
    "declines": 1.2,
    "declined": 1.2,
    "fall": 1.1,
    "falls": 1.1,
    "fell": 1.1,
    "slump": 1.4,
    "slumps": 1.4,
    "downgrade": 1.3,
    "downgraded": 1.3,
    "underperform": 1.3,
    "loss": 1.2,
    "losses": 1.2,
    "lawsuit": 1.3,
    "probe": 1.2,
    "investigation": 1.3,
    "fine": 1.1,
    "penalty": 1.2,
    "delay": 1.0,
    "delayed": 1.0,
    "delays": 1.0,
    "cut": 1.1,
    "cuts": 1.1,
    "bearish": 1.4,
    "warning": 1.2,
    "warned": 1.2,
    "weak": 1.1,
    "weakness": 1.1,
    "headwind": 1.1,
    "headwinds": 1.1,
    "recall": 1.3,
    "shortfall": 1.3,
    "layoffs": 1.2,
    "antitrust": 1.2,
    "tariff": 1.0,
    "risk": 0.7,
    "pressure": 0.8,
}


def chunk_sequence(
    items: List[Any],
    max_tokens: int = MAX_TOKENS,
    stride: int = CHUNK_STRIDE,
    min_chunk_tokens: int = MIN_CHUNK_TOKENS,
) -> Tuple[List[List[Any]], bool]:
    """Split a token list into overlapping windows respecting max_tokens and stride."""
    if len(items) <= max_tokens:
        return [items], False

    step = max(1, max_tokens - stride)
    chunks: List[List[Any]] = []
    for start in range(0, len(items), step):
        window = items[start : start + max_tokens]
        if chunks and len(window) < min_chunk_tokens:
            break
        chunks.append(window)
        if start + max_tokens >= len(items):
            break

    return chunks, True


def _softmax(logits: Tuple[float, float, float]) -> Tuple[float, float, float]:
    max_l = max(logits)
    exps = [math.exp(v - max_l) for v in logits]
    total = sum(exps)
    return (exps[0] / total, exps[1] / total, exps[2] / total)


def _mock_score_tokens(tokens: List[str]) -> Tuple[float, float, float]:
    """Calibrated lexicon-aware probability triple (p_pos, p_neg, p_neu)."""
    pos_hits = 0.0
    neg_hits = 0.0
    for tok in tokens:
        low = tok.lower()
        if low in _POSITIVE_LEXICON:
            pos_hits += _POSITIVE_LEXICON[low]
        elif low.startswith("accelerat"):
            pos_hits += 1.0
        elif low in _NEGATIVE_LEXICON:
            neg_hits += _NEGATIVE_LEXICON[low]

    if pos_hits == 0.0 and neg_hits == 0.0:
        return (0.11, 0.10, 0.79)

    pos_logit = 0.35 + pos_hits * 1.15 - neg_hits * 0.40
    neg_logit = 0.35 + neg_hits * 1.15 - pos_hits * 0.40
    neu_logit = 0.75 - 0.15 * (pos_hits + neg_hits)
    return _softmax((pos_logit, neg_logit, neu_logit))


class FinBERTEngine:
    """Lazy-loading FinBERT sentiment scorer with 512-token chunking and mock fallback."""

    def __init__(
        self,
        mode: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> None:
        settings = get_settings()
        self.mode = (mode or settings.quietsignal_finbert_mode or "lazy").lower().strip()
        self.model_name = model_name or settings.quietsignal_finbert_model or MODEL_NAME
        self._tokenizer: Any = None
        self._model: Any = None
        self._torch: Any = None
        self._live_unavailable = False

    def _ensure_live_model(self) -> bool:
        if self.mode == "mock" or self._live_unavailable:
            return False
        if self._model is not None and self._tokenizer is not None:
            return True
        try:
            import torch  # type: ignore
            from transformers import AutoModelForSequenceClassification, AutoTokenizer  # type: ignore

            self._torch = torch
            self._tokenizer = AutoTokenizer.from_pretrained(self.model_name)
            self._model = AutoModelForSequenceClassification.from_pretrained(self.model_name)
            self._model.eval()
            return True
        except Exception as exc:
            logger.warning(
                "Live FinBERT (%s) unavailable (%s); falling back to mock-lexicon@v1.",
                self.model_name,
                exc,
            )
            self._live_unavailable = True
            return False

    def _score_live_text(self, text: str) -> Dict[str, Any]:
        torch = self._torch
        tokenizer = self._tokenizer
        model = self._model

        encoded_ids: List[int] = tokenizer.encode(text, add_special_tokens=False)
        # Reserve 2 positions for [CLS] and [SEP] when constructing model chunks.
        content_limit = MAX_TOKENS - 2
        chunks, was_chunked = chunk_sequence(
            encoded_ids,
            max_tokens=content_limit,
            stride=CHUNK_STRIDE,
            min_chunk_tokens=MIN_CHUNK_TOKENS,
        )

        cls_id = tokenizer.cls_token_id
        sep_id = tokenizer.sep_token_id
        weighted_probs = np.zeros(3, dtype=float)
        total_weight = 0.0

        # ProsusAI/finbert id2label mapping: 0=positive, 1=negative, 2=neutral
        id2label = getattr(model.config, "id2label", {0: "positive", 1: "negative", 2: "neutral"})
        idx_map: Dict[str, int] = {}
        for idx, lbl in id2label.items():
            idx_map[str(lbl).lower()] = int(idx)
        pos_idx = idx_map.get("positive", 0)
        neg_idx = idx_map.get("negative", 1)
        neu_idx = idx_map.get("neutral", 2)

        with torch.no_grad():
            for chunk in chunks:
                seq = ([cls_id] if cls_id is not None else []) + chunk + (
                    [sep_id] if sep_id is not None else []
                )
                input_ids = torch.tensor([seq], dtype=torch.long)
                attention_mask = torch.ones_like(input_ids)
                outputs = model(input_ids=input_ids, attention_mask=attention_mask)
                probs = torch.softmax(outputs.logits[0], dim=-1).cpu().numpy()
                weight = float(max(1, len(chunk)))
                weighted_probs += np.array(
                    [probs[pos_idx], probs[neg_idx], probs[neu_idx]], dtype=float
                ) * weight
                total_weight += weight

        avg_probs = weighted_probs / max(1.0, total_weight)
        p_pos, p_neg, p_neu = float(avg_probs[0]), float(avg_probs[1]), float(avg_probs[2])
        return {
            "model_version": f"{self.model_name}@v1",
            "p_positive": round(p_pos, 6),
            "p_negative": round(p_neg, 6),
            "p_neutral": round(p_neu, 6),
            "net_score": round(p_pos - p_neg, 6),
            "confidence": round(max(p_pos, p_neg, p_neu), 6),
            "was_chunked": was_chunked,
        }

    def _score_mock_text(self, text: str) -> Dict[str, Any]:
        words = _WORD_RE.findall(text)
        chunks, was_chunked = chunk_sequence(
            words,
            max_tokens=MAX_TOKENS,
            stride=CHUNK_STRIDE,
            min_chunk_tokens=MIN_CHUNK_TOKENS,
        )
        weighted = np.zeros(3, dtype=float)
        total_w = 0.0
        for chunk in chunks:
            probs = _mock_score_tokens(chunk)
            weight = float(max(1, len(chunk)))
            weighted += np.array(probs, dtype=float) * weight
            total_w += weight

        avg = weighted / max(1.0, total_w)
        p_pos, p_neg, p_neu = float(avg[0]), float(avg[1]), float(avg[2])
        return {
            "model_version": "mock-lexicon@v1",
            "p_positive": round(p_pos, 6),
            "p_negative": round(p_neg, 6),
            "p_neutral": round(p_neu, 6),
            "net_score": round(p_pos - p_neg, 6),
            "confidence": round(max(p_pos, p_neg, p_neu), 6),
            "was_chunked": was_chunked,
        }

    def score_text(self, text: str) -> Dict[str, Any]:
        """Score a headline or multi-paragraph financial text with 512-token chunking."""
        cleaned = (text or "").strip()
        if not cleaned:
            return {
                "model_version": "mock-lexicon@v1" if self.mode == "mock" else f"{self.model_name}@v1",
                "p_positive": 0.05,
                "p_negative": 0.05,
                "p_neutral": 0.90,
                "net_score": 0.0,
                "confidence": 0.90,
                "was_chunked": False,
            }
        if self._ensure_live_model():
            return self._score_live_text(cleaned)
        return self._score_mock_text(cleaned)

    def score_articles(self, articles: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Score a list of article dicts containing `id`, `title`, and optional `summary`."""
        now_utc = datetime.now(timezone.utc).isoformat()
        results: List[Dict[str, Any]] = []
        for art in articles:
            title = (art.get("title") or "").strip()
            summary = (art.get("summary") or "").strip()
            text = f"{title}. {summary}" if summary else title
            scored = self.score_text(text)
            scored["article_id"] = int(art["id"])
            scored["scored_at_utc"] = now_utc
            results.append(scored)
        return results


def aggregate_daily_sentiment(
    df: pd.DataFrame,
    mode: str = "intensity_weighted",
    min_articles: int = 1,
    fast_window: int = 3,
    slow_window: int = 10,
) -> pd.DataFrame:
    """Aggregate article-level sentiment probabilities to daily signal series.

    Modes:
    - `simple_mean`: unweighted mean of `net_score` per `effective_trade_date`
    - `intensity_weighted`: weights each article by `clip(1.0 - p_neutral, 0.05, 1.0)`
    """
    cols = [
        "trade_date",
        "daily_score",
        "p_positive",
        "p_negative",
        "p_neutral",
        "article_count",
        "sma_fast",
        "sma_slow",
        "delta_1d",
    ]
    if df is None or df.empty:
        return pd.DataFrame(columns=cols)

    records: List[Dict[str, Any]] = []
    for trade_date, grp in df.groupby("effective_trade_date", sort=True):
        count = int(len(grp))
        if count < min_articles:
            continue

        scores = grp["net_score"].to_numpy(dtype=float)
        p_pos = grp["p_positive"].to_numpy(dtype=float)
        p_neg = grp["p_negative"].to_numpy(dtype=float)
        p_neu = grp["p_neutral"].to_numpy(dtype=float)

        if mode == "simple_mean":
            daily_score = float(np.mean(scores))
        else:
            weights = np.clip(1.0 - p_neu, 0.05, 1.0)
            daily_score = float(np.average(scores, weights=weights))

        records.append(
            {
                "trade_date": str(trade_date)[:10],
                "daily_score": daily_score,
                "p_positive": float(np.mean(p_pos)),
                "p_negative": float(np.mean(p_neg)),
                "p_neutral": float(np.mean(p_neu)),
                "article_count": count,
            }
        )

    if not records:
        return pd.DataFrame(columns=cols)

    daily_df = pd.DataFrame(records).sort_values("trade_date").reset_index(drop=True)
    daily_df["sma_fast"] = (
        daily_df["daily_score"].rolling(window=max(1, fast_window), min_periods=1).mean()
    )
    daily_df["sma_slow"] = (
        daily_df["daily_score"].rolling(window=max(1, slow_window), min_periods=1).mean()
    )
    daily_df["delta_1d"] = daily_df["daily_score"].diff().fillna(0.0)
    return daily_df
