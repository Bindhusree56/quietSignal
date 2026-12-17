import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { apiClient } from "./api/client";
import { AlphaErosionWaterfall } from "./components/AlphaErosionWaterfall";
import { CommandStrip } from "./components/CommandStrip";
import { DualChart } from "./components/DualChart";
import { ExplainabilityDrawer } from "./components/ExplainabilityDrawer";
import { ExplainabilityTimeline } from "./components/ExplainabilityTimeline";
import { FooterDisclaimer } from "./components/FooterDisclaimer";
import { KpiStrip } from "./components/KpiStrip";
import { StatusBanner, type BannerNotice } from "./components/StatusBanner";
import { StrategyInspector } from "./components/StrategyInspector";
import { TradeAuditPopover } from "./components/TradeAuditPopover";
import type {
  AnomalySummary,
  BacktestRequest,
  BacktestResponse,
  ExplainResponse,
  FrictionPreset,
  ThemeMode,
  TradeRecord,
  WindowOption,
} from "./types/api";

const DEFAULT_TICKERS = ["AAPL", "NVDA", "TSLA", "TCS.NS", "RELIANCE.NS"];
const THEME_KEY = "quietsignal-theme";

function isIndiaTicker(symbol: string): boolean {
  const upper = symbol.toUpperCase().trim();
  return upper.endsWith(".NS") || upper.endsWith(".BO");
}

function getInitialTheme(): ThemeMode {
  try {
    const saved = localStorage.getItem(THEME_KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // ignore storage errors
  }
  return "dark";
}

function defaultParamsForTicker(
  ticker: string,
  windowOpt: WindowOption = "1Y"
): BacktestRequest {
  const isIndia = isIndiaTicker(ticker);
  return {
    ticker,
    window: windowOpt,
    initial_capital: 100_000,
    buy_threshold: 0.35,
    sell_threshold: -0.25,
    fast_window: 3,
    slow_window: 10,
    use_crossover_confirm: false,
    aggregation_mode: "intensity_weighted",
    min_articles: 1,
    risk_free_rate_annual: isIndia ? 0.065 : 0.04,
    friction_preset: isIndia ? "india_nse_delivery" : "us_retail",
    custom_slippage_bps: null,
    train_split_pct: 0.70,
    anomaly_delta_threshold: 0.40,
  };
}

export const App: React.FC = () => {
  const [theme, setTheme] = useState<ThemeMode>(getInitialTheme);
  const [quickTickers, setQuickTickers] = useState<string[]>(DEFAULT_TICKERS);
  const [params, setParams] = useState<BacktestRequest>(() => defaultParamsForTicker("AAPL", "1Y"));
  const [result, setResult] = useState<BacktestResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [ingesting, setIngesting] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [ingestWarnings, setIngestWarnings] = useState<string[]>([]);
  const [dismissedIds, setDismissedIds] = useState<Set<string>>(new Set());

  const [drawerOpen, setDrawerOpen] = useState<boolean>(false);
  const [drawerLoading, setDrawerLoading] = useState<boolean>(false);
  const [drawerError, setDrawerError] = useState<string | null>(null);
  const [drawerData, setDrawerData] = useState<ExplainResponse | null>(null);
  const [selectedAnomalyDate, setSelectedAnomalyDate] = useState<string | null>(null);
  const drawerTriggerRef = useRef<HTMLButtonElement | null>(null);

  const [auditTrade, setAuditTrade] = useState<TradeRecord | null>(null);
  const auditTriggerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  const executeBacktest = useCallback(async (req: BacktestRequest) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const data = await apiClient.runBacktest(req);
      setResult(data);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to run backtest.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    apiClient
      .getTickers()
      .then((res) => {
        const curated = res.tickers.filter((t) => t.is_curated).map((t) => t.ticker);
        if (curated.length > 0) setQuickTickers(curated);
      })
      .catch(() => {
        // fallback to DEFAULT_TICKERS
      });

    void executeBacktest(defaultParamsForTicker("AAPL", "1Y"));
  }, [executeBacktest]);

  const handleSelectTicker = (rawTicker: string) => {
    const symbol = rawTicker.toUpperCase().trim();
    const isIndia = isIndiaTicker(symbol);
    const nextParams: BacktestRequest = {
      ...params,
      ticker: symbol,
      friction_preset: isIndia ? "india_nse_delivery" : "us_retail",
      risk_free_rate_annual: isIndia ? 0.065 : 0.04,
    };
    setParams(nextParams);
    setIngestWarnings([]);
    setSelectedAnomalyDate(null);
    setDrawerOpen(false);
    setAuditTrade(null);
    void executeBacktest(nextParams);
  };

  const handleSelectWindow = (win: WindowOption) => {
    const nextParams: BacktestRequest = { ...params, window: win };
    setParams(nextParams);
    void executeBacktest(nextParams);
  };

  const handleSelectFriction = (preset: FrictionPreset) => {
    const nextParams: BacktestRequest = { ...params, friction_preset: preset };
    setParams(nextParams);
    void executeBacktest(nextParams);
  };

  const handleIngestRefresh = async () => {
    setIngesting(true);
    setErrorMsg(null);
    const today = new Date();
    const endStr = today.toISOString().slice(0, 10);
    const startDt = new Date(today.getTime() - 365 * 24 * 60 * 60 * 1000);
    const startStr = startDt.toISOString().slice(0, 10);

    try {
      const resp = await apiClient.runIngest({
        ticker: params.ticker,
        start_date: startStr,
        end_date: endStr,
      });
      setIngestWarnings(resp.warnings);
      setDismissedIds((prev) => {
        const next = new Set(prev);
        next.delete("ingest-warn");
        return next;
      });
      await executeBacktest(params);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Live ingestion failed.");
    } finally {
      setIngesting(false);
    }
  };

  const handleSelectAnomaly = async (
    anomaly: AnomalySummary,
    triggerEl: HTMLButtonElement
  ) => {
    drawerTriggerRef.current = triggerEl;
    setSelectedAnomalyDate(anomaly.trade_date);
    setDrawerOpen(true);
    setDrawerLoading(true);
    setDrawerError(null);

    try {
      const resp = await apiClient.explainDate({
        ticker: params.ticker,
        trade_date: anomaly.trade_date,
        daily_score: anomaly.daily_score,
        delta_score: anomaly.delta_score,
      });
      setDrawerData(resp);
      setResult((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          anomalies: prev.anomalies.map((item) =>
            item.trade_date === anomaly.trade_date
              ? {
                  ...item,
                  summary_text: resp.summary_text,
                  confidence_label: resp.confidence_label,
                  llm_model: resp.llm_model,
                }
              : item
          ),
        };
      });
    } catch (err) {
      setDrawerError(err instanceof Error ? err.message : "Unable to load explanation.");
    } finally {
      setDrawerLoading(false);
    }
  };

  const handleCloseDrawer = useCallback(() => {
    setDrawerOpen(false);
    setTimeout(() => {
      drawerTriggerRef.current?.focus();
    }, 0);
  }, []);

  const handleInspectTrade = useCallback(
    (trade: TradeRecord, triggerEl?: HTMLElement | null) => {
      auditTriggerRef.current = triggerEl ?? null;
      setAuditTrade(trade);
    },
    []
  );

  const handleCloseTradeAudit = useCallback(() => {
    setAuditTrade(null);
    setTimeout(() => {
      auditTriggerRef.current?.focus();
    }, 0);
  }, []);

  const notices: BannerNotice[] = useMemo(() => {
    const items: BannerNotice[] = [];
    if (errorMsg) {
      items.push({ id: "api-err", label: "Notice", message: errorMsg });
    }
    if (result?.data_source === "demo_seed") {
      items.push({
        id: "demo-seed",
        label: "Demo Data",
        message: `Viewing deterministic offline demo data for ${result.ticker} (${result.exchange_tz}). Use Ingest / Refresh to fetch live Yahoo/RSS feeds.`,
      });
    }
    if (result?.low_sample_warning) {
      items.push({
        id: "low-sample",
        label: "Low Sample Warning",
        message: `Only ${result.closed_trades} closed trade(s) in this window (< 15 minimum); Sharpe and win-rate statistics carry high variance.`,
      });
    }
    if (ingestWarnings.length > 0) {
      items.push({
        id: "ingest-warn",
        label: "Ingestion Fallback",
        message: ingestWarnings.join(" "),
      });
    }
    return items.filter((item) => !dismissedIds.has(item.id));
  }, [errorMsg, result, ingestWarnings, dismissedIds]);

  const handleDismissNotice = (id: string) => {
    setDismissedIds((prev) => new Set(prev).add(id));
  };

  return (
    <div className="qs-shell">
      <CommandStrip
        ticker={params.ticker}
        quickTickers={quickTickers}
        windowOption={params.window ?? "1Y"}
        frictionPreset={params.friction_preset}
        theme={theme}
        loading={loading}
        ingesting={ingesting}
        onSelectTicker={handleSelectTicker}
        onSelectWindow={handleSelectWindow}
        onSelectFriction={handleSelectFriction}
        onToggleTheme={() => setTheme((prev) => (prev === "dark" ? "light" : "dark"))}
        onIngestRefresh={handleIngestRefresh}
      />

      <main className="qs-container">
        <StatusBanner notices={notices} onDismiss={handleDismissNotice} />

        {result ? (
          <>
            <KpiStrip result={result} riskFreeRateAnnual={params.risk_free_rate_annual} />

            <AlphaErosionWaterfall result={result} frictionPreset={params.friction_preset} />

            <div className="qs-main-split">
              <DualChart result={result} theme={theme} onInspectTrade={handleInspectTrade} />
              <ExplainabilityTimeline
                anomalies={result.anomalies}
                selectedDate={selectedAnomalyDate}
                onSelectAnomaly={handleSelectAnomaly}
              />
            </div>

            <StrategyInspector
              params={params}
              loading={loading}
              onChange={setParams}
              onApply={() => void executeBacktest(params)}
            />
          </>
        ) : (
          <div
            className="qs-card"
            style={{ padding: 48, textAlign: "center", color: "var(--text-secondary)", fontSize: 14 }}
          >
            {loading ? "Loading backtest engine..." : "Select a ticker to run a sentiment backtest."}
          </div>
        )}
      </main>

      <FooterDisclaimer />

      <ExplainabilityDrawer
        open={drawerOpen}
        loading={drawerLoading}
        error={drawerError}
        data={drawerData}
        exchangeTz={result?.exchange_tz ?? "America/New_York"}
        onClose={handleCloseDrawer}
      />

      <TradeAuditPopover
        ticker={result?.ticker ?? params.ticker}
        trade={auditTrade}
        onClose={handleCloseTradeAudit}
      />
    </div>
  );
};

export default App;
