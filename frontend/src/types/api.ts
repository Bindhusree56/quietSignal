export type ThemeMode = "dark" | "light";
export type WindowOption = "6M" | "1Y" | "2Y";
export type FrictionPreset = "us_retail" | "india_nse_delivery" | "zero_friction";
export type AggregationMode = "intensity_weighted" | "simple_mean";

export interface HealthResponse {
  status: string;
  db_ok: boolean;
  finbert_mode: string;
  llm_provider: string;
  version: string;
}

export interface TickerInfo {
  ticker: string;
  name: string;
  market: "US" | "IN";
  exchange_tz: string;
  default_friction_preset: FrictionPreset;
  default_risk_free_rate: number;
  price_rows: number;
  news_count: number;
  min_trade_date: string | null;
  max_trade_date: string | null;
  latest_source: string | null;
  model_version: string | null;
  is_curated: boolean;
}

export interface TickersResponse {
  tickers: TickerInfo[];
}

export interface IngestRequest {
  ticker: string;
  start_date: string;
  end_date: string;
  news_provider?: string;
}

export interface IngestResponse {
  ticker: string;
  prices_upserted: number;
  articles_fetched: number;
  articles_deduped: number;
  articles_scored: number;
  warnings: string[];
}

export interface BacktestRequest {
  ticker: string;
  window?: WindowOption;
  start_date?: string;
  end_date?: string;
  initial_capital?: number;
  buy_threshold: number;
  sell_threshold: number;
  fast_window: number;
  slow_window: number;
  use_crossover_confirm: boolean;
  aggregation_mode: AggregationMode;
  min_articles: number;
  risk_free_rate_annual: number;
  friction_preset: FrictionPreset;
  custom_slippage_bps: number | null;
  train_split_pct: number;
  anomaly_delta_threshold: number;
}

export interface BacktestSeriesPoint {
  trade_date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  strategy_equity: number;
  benchmark_equity: number;
  daily_score: number;
  sma_fast: number;
  sma_slow: number;
  delta_1d: number;
  article_count: number;
  position_active: boolean;
  signal_executed: "BUY" | "SELL" | null;
}

export interface TradePitAudit {
  signal_date: string;
  signal_sma_fast: number;
  signal_threshold: number;
  trigger_headline_id: number | null;
  trigger_headline_title: string | null;
  published_at_utc: string | null;
  published_at_local: string | null;
  exchange_close_cutoff: string;
  rolled_over_after_hours: boolean;
  effective_trade_date: string;
  execution_date: string;
  execution_open_price: number;
  execution_fill_price: number;
  look_ahead_gap_verified: boolean;
}

export interface TradeRecord {
  trade_date: string;
  action: "BUY" | "SELL";
  fill_price: number;
  shares: number;
  fee_paid: number;
  return_pct: number | null;
  pnl: number | null;
  pit_audit: TradePitAudit;
}

export interface AlphaErosionSummary {
  gross_return_pct: number;
  after_slippage_return_pct: number;
  net_return_pct: number;
  slippage_drag_pct: number;
  tax_fee_drag_pct: number;
  total_drag_pct: number;
  benchmark_net_return_pct: number;
  total_fees_paid: number;
  total_slippage_cost: number;
  friction_label: string;
}

export interface AnomalySummary {
  trade_date: string;
  daily_score: number;
  delta_score: number;
  article_count: number;
  summary_text: string | null;
  confidence_label: "high" | "medium" | "insufficient_evidence" | null;
  llm_model: string | null;
}

export interface FrictionProfile {
  preset: FrictionPreset;
  buy_fee_bps: number;
  sell_fee_bps: number;
  slippage_bps: number;
  effective_slippage_bps: number;
  label: string;
}

export interface BacktestResponse {
  run_id: string;
  ticker: string;
  exchange_tz: string;
  data_source: string;
  start_date: string;
  end_date: string;
  params: Record<string, unknown>;
  friction_profile: FrictionProfile;
  alpha_erosion: AlphaErosionSummary;
  strategy_return_pct: number;
  benchmark_return_pct: number;
  alpha_vs_benchmark_pct: number;
  sharpe_ratio: number;
  max_drawdown_pct: number;
  benchmark_max_drawdown_pct: number;
  closed_trades: number;
  win_rate_pct: number;
  profit_factor: number | null;
  exposure_pct: number;
  total_fees_paid: number;
  low_sample_warning: boolean;
  split_date: string;
  in_sample_return_pct: number;
  out_of_sample_return_pct: number;
  series: BacktestSeriesPoint[];
  trades: TradeRecord[];
  anomalies: AnomalySummary[];
}

export interface ArticleRecord {
  id: number;
  ticker: string;
  published_at_utc: string;
  effective_trade_date: string;
  title: string;
  summary: string | null;
  url: string | null;
  source_domain: string | null;
  canonical_hash: string;
  syndication_count: number;
  provider: string;
  model_version: string | null;
  p_positive: number | null;
  p_negative: number | null;
  p_neutral: number | null;
  net_score: number | null;
  confidence: number | null;
  was_chunked: number | null;
  scored_at_utc: string | null;
}

export interface ExplainRequest {
  ticker: string;
  trade_date: string;
  daily_score: number;
  delta_score: number;
  force_refresh?: boolean;
}

export interface ExplainResponse {
  ticker: string;
  trade_date: string;
  daily_score: number;
  delta_score: number;
  summary_text: string;
  key_drivers: string[];
  cited_article_ids: number[];
  confidence_label: "high" | "medium" | "insufficient_evidence";
  llm_model: string;
  cached: boolean;
  articles: ArticleRecord[];
}
