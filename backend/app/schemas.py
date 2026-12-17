"""Pydantic v2 request and response schemas mirroring the TypeScript API contract."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, model_validator


class HealthResponse(BaseModel):
    status: str
    db_ok: bool
    finbert_mode: str
    llm_provider: str
    version: str


class TickerInfo(BaseModel):
    ticker: str
    name: str
    market: Literal["US", "IN"]
    exchange_tz: str
    default_friction_preset: str
    default_risk_free_rate: float
    price_rows: int = 0
    news_count: int = 0
    min_trade_date: Optional[str] = None
    max_trade_date: Optional[str] = None
    latest_source: Optional[str] = None
    model_version: Optional[str] = None
    is_curated: bool = True


class TickersResponse(BaseModel):
    tickers: List[TickerInfo]


class IngestRequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=24)
    start_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    news_provider: Optional[str] = None

    @model_validator(mode="after")
    def validate_dates(self) -> "IngestRequest":
        if self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date.")
        return self


class IngestResponse(BaseModel):
    ticker: str
    prices_upserted: int
    articles_fetched: int
    articles_deduped: int
    articles_scored: int
    warnings: List[str]


class BacktestRequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=24)
    window: Optional[Literal["6M", "1Y", "2Y"]] = "1Y"
    start_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    initial_capital: float = Field(default=100_000.0, gt=0)
    buy_threshold: float = Field(default=0.35, ge=-1.0, le=1.0)
    sell_threshold: float = Field(default=-0.25, ge=-1.0, le=1.0)
    fast_window: int = Field(default=3, ge=1, le=30)
    slow_window: int = Field(default=10, ge=2, le=90)
    use_crossover_confirm: bool = False
    aggregation_mode: Literal["intensity_weighted", "simple_mean"] = "intensity_weighted"
    min_articles: int = Field(default=1, ge=1, le=20)
    risk_free_rate_annual: float = Field(default=0.04, ge=0.0, le=0.25)
    friction_preset: Literal["us_retail", "india_nse_delivery", "zero_friction"] = "us_retail"
    custom_slippage_bps: Optional[float] = Field(default=None, ge=0.0, le=500.0)
    train_split_pct: float = Field(default=0.70, ge=0.50, le=0.90)
    anomaly_delta_threshold: float = Field(default=0.40, ge=0.05, le=2.0)

    @model_validator(mode="after")
    def validate_dates(self) -> "BacktestRequest":
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date.")
        return self


class BacktestSeriesPoint(BaseModel):
    trade_date: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    strategy_equity: float
    benchmark_equity: float
    daily_score: float
    sma_fast: float
    sma_slow: float
    delta_1d: float
    article_count: int
    position_active: bool
    signal_executed: Optional[Literal["BUY", "SELL"]] = None


class TradePitAudit(BaseModel):
    signal_date: str
    signal_sma_fast: float
    signal_threshold: float
    trigger_headline_id: Optional[int] = None
    trigger_headline_title: Optional[str] = None
    published_at_utc: Optional[str] = None
    published_at_local: Optional[str] = None
    exchange_close_cutoff: str
    rolled_over_after_hours: bool
    effective_trade_date: str
    execution_date: str
    execution_open_price: float
    execution_fill_price: float
    look_ahead_gap_verified: bool


class TradeRecord(BaseModel):
    trade_date: str
    action: Literal["BUY", "SELL"]
    fill_price: float
    shares: float
    fee_paid: float
    return_pct: Optional[float] = None
    pnl: Optional[float] = None
    pit_audit: TradePitAudit


class AlphaErosionSummary(BaseModel):
    gross_return_pct: float
    after_slippage_return_pct: float
    net_return_pct: float
    slippage_drag_pct: float
    tax_fee_drag_pct: float
    total_drag_pct: float
    benchmark_net_return_pct: float
    total_fees_paid: float
    total_slippage_cost: float
    friction_label: str


class AnomalySummary(BaseModel):
    trade_date: str
    daily_score: float
    delta_score: float
    article_count: int
    summary_text: Optional[str] = None
    confidence_label: Optional[str] = None
    llm_model: Optional[str] = None


class FrictionProfile(BaseModel):
    preset: str
    buy_fee_bps: float
    sell_fee_bps: float
    slippage_bps: float
    effective_slippage_bps: float
    label: str


class BacktestResponse(BaseModel):
    run_id: str
    ticker: str
    exchange_tz: str
    data_source: str
    start_date: str
    end_date: str
    params: Dict[str, Any]
    friction_profile: FrictionProfile
    alpha_erosion: AlphaErosionSummary
    strategy_return_pct: float
    benchmark_return_pct: float
    alpha_vs_benchmark_pct: float
    sharpe_ratio: float
    max_drawdown_pct: float
    benchmark_max_drawdown_pct: float
    closed_trades: int
    win_rate_pct: float
    profit_factor: Optional[float] = None
    exposure_pct: float
    total_fees_paid: float
    low_sample_warning: bool
    split_date: str
    in_sample_return_pct: float
    out_of_sample_return_pct: float
    series: List[BacktestSeriesPoint]
    trades: List[TradeRecord]
    anomalies: List[AnomalySummary]


class AnomaliesResponse(BaseModel):
    ticker: str
    delta_threshold: float
    anomalies: List[AnomalySummary]


class ExplainRequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=24)
    trade_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    daily_score: float
    delta_score: float
    force_refresh: bool = False


class ArticleRecord(BaseModel):
    id: int
    ticker: str
    published_at_utc: str
    effective_trade_date: str
    title: str
    summary: Optional[str] = None
    url: Optional[str] = None
    source_domain: Optional[str] = None
    canonical_hash: str
    syndication_count: int
    provider: str
    model_version: Optional[str] = None
    p_positive: Optional[float] = None
    p_negative: Optional[float] = None
    p_neutral: Optional[float] = None
    net_score: Optional[float] = None
    confidence: Optional[float] = None
    was_chunked: Optional[int] = None
    scored_at_utc: Optional[str] = None


class ExplainResponse(BaseModel):
    ticker: str
    trade_date: str
    daily_score: float
    delta_score: float
    summary_text: str
    key_drivers: List[str]
    cited_article_ids: List[int]
    confidence_label: Literal["high", "medium", "insufficient_evidence"]
    llm_model: str
    cached: bool
    articles: List[ArticleRecord]


class ArticlesResponse(BaseModel):
    ticker: str
    trade_date: Optional[str] = None
    articles: List[ArticleRecord]
