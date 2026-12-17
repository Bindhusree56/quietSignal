"""Swappable price and news provider protocols and implementations."""

from __future__ import annotations

import html
import logging
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple
from urllib.parse import quote_plus, urlparse

import feedparser
import httpx
import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)


class PriceProvider(Protocol):
    """Protocol for historical OHLCV price providers."""

    def fetch_prices(
        self, ticker: str, start_date: str, end_date: str
    ) -> Tuple[pd.DataFrame, List[str]]:
        """Return normalized OHLCV DataFrame and any non-fatal warnings."""
        ...


class NewsProvider(Protocol):
    """Protocol for historical/recent ticker news providers."""

    name: str

    def fetch_news(
        self, ticker: str, start_date: str, end_date: str
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        """Return raw article dicts and any non-fatal warnings."""
        ...


def validate_ohlc_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize yfinance columns and enforce OHLC integrity constraints."""
    if df is None or df.empty:
        return pd.DataFrame(columns=["trade_date", "open", "high", "low", "close", "volume"])

    out = df.copy()
    if isinstance(out.columns, pd.MultiIndex):
        out.columns = [str(c[0]).lower() for c in out.columns]
    else:
        out.columns = [str(c).lower() for c in out.columns]

    if "trade_date" not in out.columns:
        out = out.reset_index()
        date_col = out.columns[0]
        out = out.rename(columns={date_col: "trade_date"})

    required = ["trade_date", "open", "high", "low", "close", "volume"]
    missing = [c for c in required if c not in out.columns]
    if missing:
        raise ValueError(f"Missing required OHLCV columns: {missing}")

    out = out[required].copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"]).dt.strftime("%Y-%m-%d")
    for col in ("open", "high", "low", "close"):
        out[col] = pd.to_numeric(out[col], errors="coerce")
    out["volume"] = pd.to_numeric(out["volume"], errors="coerce").fillna(0).astype(int)

    out = out.dropna(subset=["trade_date", "open", "high", "low", "close"])
    max_ocl = out[["open", "close", "low"]].max(axis=1)
    min_och = out[["open", "close", "high"]].min(axis=1)
    valid_mask = (
        (out["open"] > 0)
        & (out["close"] > 0)
        & (out["high"] >= max_ocl)
        & (out["low"] <= min_och)
    )
    out = out[valid_mask].drop_duplicates(subset=["trade_date"]).sort_values("trade_date")
    return out.reset_index(drop=True)


class YFinancePriceProvider:
    """Yahoo Finance OHLCV downloader with exponential backoff and integrity checks."""

    def __init__(
        self,
        max_retries: int = 3,
        backoff_seconds: Tuple[float, ...] = (2.0, 4.0, 8.0),
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.sleep_fn = sleep_fn

    def fetch_prices(
        self, ticker: str, start_date: str, end_date: str
    ) -> Tuple[pd.DataFrame, List[str]]:
        warnings: List[str] = []
        last_err: Optional[Exception] = None

        for attempt in range(self.max_retries):
            try:
                raw = yf.download(
                    ticker,
                    start=start_date,
                    end=end_date,
                    auto_adjust=True,
                    multi_level_index=False,
                    progress=False,
                    threads=False,
                )
                cleaned = validate_ohlc_dataframe(raw)
                if cleaned.empty:
                    warnings.append(
                        f"yfinance returned no valid OHLCV rows for {ticker}; falling back to cached SQLite data."
                    )
                return cleaned, warnings
            except Exception as exc:  # pragma: no cover - network/rate-limit guard
                last_err = exc
                logger.warning(
                    "yfinance attempt %d/%d failed for %s: %s",
                    attempt + 1,
                    self.max_retries,
                    ticker,
                    exc,
                )
                if attempt < self.max_retries - 1:
                    delay = self.backoff_seconds[min(attempt, len(self.backoff_seconds) - 1)]
                    self.sleep_fn(delay)

        warnings.append(
            f"yfinance unavailable for {ticker} ({last_err}); using cached SQLite prices if present."
        )
        return pd.DataFrame(columns=["trade_date", "open", "high", "low", "close", "volume"]), warnings


class FinnhubNewsProvider:
    """Finnhub company news provider (US equities, 1-year free window)."""

    name = "finnhub"

    def __init__(self, api_key: str, timeout: float = 10.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    def fetch_news(
        self, ticker: str, start_date: str, end_date: str
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        warnings: List[str] = []
        if not self.api_key:
            return [], ["FINNHUB_API_KEY is not configured."]
        if ticker.upper().endswith((".NS", ".BO")):
            return [], [f"Finnhub company-news primarily supports US symbols; skipping for {ticker}."]

        url = "https://finnhub.io/api/v1/company-news"
        params = {"symbol": ticker.upper(), "from": start_date[:10], "to": end_date[:10], "token": self.api_key}
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(url, params=params)
                if resp.status_code == 429:
                    return [], ["Finnhub rate limit reached; using available cached articles."]
                resp.raise_for_status()
                items = resp.json()
        except Exception as exc:
            return [], [f"Finnhub fetch failed for {ticker}: {exc}"]

        articles: List[Dict[str, Any]] = []
        for item in items if isinstance(items, list) else []:
            title = (item.get("headline") or "").strip()
            ts = item.get("datetime")
            if not title or not ts:
                continue
            pub_utc = datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()
            link = item.get("url") or ""
            domain = urlparse(link).netloc.replace("www.", "") or item.get("source") or "finnhub"
            articles.append(
                {
                    "published_at_utc": pub_utc,
                    "title": title,
                    "summary": (item.get("summary") or "").strip() or None,
                    "url": link or None,
                    "source_domain": domain,
                    "provider": self.name,
                }
            )
        return articles, warnings


class AlpacaNewsProvider:
    """Alpaca Benzinga historical news provider."""

    name = "alpaca"

    def __init__(self, api_key: str, secret_key: str, timeout: float = 10.0) -> None:
        self.api_key = api_key
        self.secret_key = secret_key
        self.timeout = timeout

    def fetch_news(
        self, ticker: str, start_date: str, end_date: str
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        if not (self.api_key and self.secret_key):
            return [], ["Alpaca API credentials are not configured."]
        url = "https://data.alpaca.markets/v1beta1/news"
        headers = {
            "APCA-API-KEY-ID": self.api_key,
            "APCA-API-SECRET-KEY": self.secret_key,
        }
        params = {
            "symbols": ticker.upper(),
            "start": f"{start_date[:10]}T00:00:00Z",
            "end": f"{end_date[:10]}T23:59:59Z",
            "limit": 50,
            "sort": "desc",
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(url, headers=headers, params=params)
                resp.raise_for_status()
                payload = resp.json()
        except Exception as exc:
            return [], [f"Alpaca news fetch failed for {ticker}: {exc}"]

        articles: List[Dict[str, Any]] = []
        for item in payload.get("news", []):
            title = (item.get("headline") or "").strip()
            created = item.get("created_at")
            if not title or not created:
                continue
            pub_dt = datetime.fromisoformat(created.replace("Z", "+00:00")).astimezone(timezone.utc)
            link = item.get("url") or ""
            domain = urlparse(link).netloc.replace("www.", "") or item.get("source") or "alpaca"
            articles.append(
                {
                    "published_at_utc": pub_dt.isoformat(),
                    "title": title,
                    "summary": (item.get("summary") or "").strip() or None,
                    "url": link or None,
                    "source_domain": domain,
                    "provider": self.name,
                }
            )
        return articles, []


class GoogleRssNewsProvider:
    """Google News RSS fallback supporting both US and India NSE tickers."""

    name = "google_rss"

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout

    def fetch_news(
        self, ticker: str, start_date: str, end_date: str
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        symbol = ticker.upper()
        if symbol.endswith((".NS", ".BO")):
            base = symbol.rsplit(".", 1)[0]
            query = f"{base} NSE stock India"
            hl, gl, ceid = "en-IN", "IN", "IN:en"
        else:
            query = f"{symbol} stock earnings news"
            hl, gl, ceid = "en-US", "US", "US:en"

        rss_url = (
            f"https://news.google.com/rss/search?q={quote_plus(query)}"
            f"&hl={hl}&gl={gl}&ceid={ceid}"
        )
        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
                resp = client.get(rss_url)
                resp.raise_for_status()
                feed = feedparser.parse(resp.text)
        except Exception as exc:
            return [], [f"Google RSS unavailable for {ticker}: {exc}"]

        articles: List[Dict[str, Any]] = []
        for entry in getattr(feed, "entries", [])[:60]:
            title = (getattr(entry, "title", "") or "").strip()
            published_raw = getattr(entry, "published", None)
            if not title or not published_raw:
                continue
            try:
                pub_dt = parsedate_to_datetime(published_raw)
                if pub_dt.tzinfo is None:
                    pub_dt = pub_dt.replace(tzinfo=timezone.utc)
                pub_utc = pub_dt.astimezone(timezone.utc)
            except Exception:
                continue

            pub_day = pub_utc.strftime("%Y-%m-%d")
            if pub_day < start_date[:10] or pub_day > end_date[:10]:
                continue

            link = getattr(entry, "link", None)
            source_obj = getattr(entry, "source", None)
            source_title = getattr(source_obj, "title", None) if source_obj else None
            domain = source_title or (urlparse(link).netloc.replace("www.", "") if link else "news.google.com")
            raw_summary = (getattr(entry, "summary", "") or "").strip()
            clean_summary = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(raw_summary))).strip()
            # Google News RSS summaries normally echo the headline + publisher name; omit if redundant.
            if not clean_summary or clean_summary.startswith(title[:40]):
                clean_summary = ""
            articles.append(
                {
                    "published_at_utc": pub_utc.isoformat(),
                    "title": title,
                    "summary": clean_summary or None,
                    "url": link,
                    "source_domain": domain,
                    "provider": self.name,
                }
            )
        return articles, []


class NullDemoProvider:
    """Offline no-op news provider that surfaces a clear informational warning."""

    name = "demo"

    def fetch_news(
        self, ticker: str, start_date: str, end_date: str
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        return [], [f"Running in offline/demo provider mode for {ticker}; using cached SQLite articles."]
