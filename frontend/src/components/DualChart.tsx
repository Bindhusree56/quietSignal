import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  ColorType,
  CrosshairMode,
  HistogramSeries,
  LineSeries,
  LineStyle,
  createChart,
  createSeriesMarkers,
  type IChartApi,
  type ISeriesApi,
  type SeriesMarker,
  type Time,
} from "lightweight-charts";
import { BarChart2, ShieldCheck, Table as TableIcon } from "lucide-react";
import type { BacktestResponse, ThemeMode, TradeRecord } from "../types/api";
import { TradeTableFallback } from "./TradeTableFallback";

interface DualChartProps {
  result: BacktestResponse;
  theme: ThemeMode;
  onInspectTrade: (trade: TradeRecord, triggerEl?: HTMLElement | null) => void;
}

interface ChartPalette {
  surface: string;
  grid: string;
  border: string;
  textPrimary: string;
  textSecondary: string;
  textMuted: string;
  signalPos: string;
  signalNeg: string;
}

function getPalette(theme: ThemeMode): ChartPalette {
  if (theme === "light") {
    return {
      surface: "#FFFFFF",
      grid: "#F1F5F9",
      border: "#E2E8F0",
      textPrimary: "#0F172A",
      textSecondary: "#64748B",
      textMuted: "#64748B",
      signalPos: "#059669",
      signalNeg: "#DC2626",
    };
  }
  return {
    surface: "#111827",
    grid: "#1A2232",
    border: "#1F2937",
    textPrimary: "#F9FAFB",
    textSecondary: "#9CA3AF",
    textMuted: "#9CA3AF",
    signalPos: "#10B981",
    signalNeg: "#EF4444",
  };
}

export const DualChart: React.FC<DualChartProps> = ({ result, theme, onInspectTrade }) => {
  const [viewMode, setViewMode] = useState<"chart" | "table">("chart");
  const [splitCoord, setSplitCoord] = useState<number | null>(null);
  const [auditHintOpen, setAuditHintOpen] = useState<boolean>(false);

  const stackRef = useRef<HTMLDivElement | null>(null);
  const topContainerRef = useRef<HTMLDivElement | null>(null);
  const bottomContainerRef = useRef<HTMLDivElement | null>(null);

  const topChartRef = useRef<IChartApi | null>(null);
  const bottomChartRef = useRef<IChartApi | null>(null);
  const priceSeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const stratSeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const benchSeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const sentSeriesRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const markersApiRef = useRef<ReturnType<typeof createSeriesMarkers<Time>> | null>(null);

  const palette = useMemo(() => getPalette(theme), [theme]);

  useEffect(() => {
    if (viewMode !== "chart") return;
    const topEl = topContainerRef.current;
    const bottomEl = bottomContainerRef.current;
    const stackEl = stackRef.current;
    if (!topEl || !bottomEl || !stackEl) return;

    const commonOptions = {
      layout: {
        background: { type: ColorType.Solid, color: palette.surface },
        textColor: palette.textSecondary,
        fontFamily: '"Inter", system-ui, -apple-system, sans-serif',
        fontSize: 11,
      },
      grid: {
        vertLines: { color: palette.grid },
        horzLines: { color: palette.grid },
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: { color: palette.textMuted, width: 1 as const, style: LineStyle.Dashed },
        horzLine: { color: palette.textMuted, width: 1 as const, style: LineStyle.Dashed },
      },
      rightPriceScale: {
        borderColor: palette.border,
        minimumWidth: 74,
      },
      timeScale: {
        borderColor: palette.border,
        timeVisible: false,
      },
    };

    const topChart = createChart(topEl, {
      ...commonOptions,
      width: topEl.clientWidth,
      height: 270,
      timeScale: {
        ...commonOptions.timeScale,
        visible: false,
      },
    });

    const bottomChart = createChart(bottomEl, {
      ...commonOptions,
      width: bottomEl.clientWidth,
      height: 240,
    });

    const priceSeries = topChart.addSeries(LineSeries, {
      color: palette.textPrimary,
      lineWidth: 2,
      priceLineVisible: false,
      lastValueVisible: true,
    });

    const stratSeries = bottomChart.addSeries(LineSeries, {
      color: palette.signalPos,
      lineWidth: 3,
      lineStyle: LineStyle.Solid,
      priceLineVisible: false,
      lastValueVisible: true,
    });

    const benchSeries = bottomChart.addSeries(LineSeries, {
      color: palette.textSecondary,
      lineWidth: 2,
      lineStyle: LineStyle.Dashed,
      priceLineVisible: false,
      lastValueVisible: true,
    });

    const sentSeries = bottomChart.addSeries(HistogramSeries, {
      priceScaleId: "sentiment",
      priceLineVisible: false,
      lastValueVisible: false,
      base: 0,
    });

    bottomChart.priceScale("right").applyOptions({
      scaleMargins: { top: 0.08, bottom: 0.34 },
    });
    bottomChart.priceScale("sentiment").applyOptions({
      scaleMargins: { top: 0.72, bottom: 0.02 },
      visible: false,
    });

    topChartRef.current = topChart;
    bottomChartRef.current = bottomChart;
    priceSeriesRef.current = priceSeries;
    stratSeriesRef.current = stratSeries;
    benchSeriesRef.current = benchSeries;
    sentSeriesRef.current = sentSeries;

    const priceData = result.series.map((p) => ({
      time: p.trade_date as Time,
      value: p.close,
    }));
    const stratData = result.series.map((p) => ({
      time: p.trade_date as Time,
      value: p.strategy_equity,
    }));
    const benchData = result.series.map((p) => ({
      time: p.trade_date as Time,
      value: p.benchmark_equity,
    }));
    const sentData = result.series.map((p) => ({
      time: p.trade_date as Time,
      value: p.daily_score,
      color: p.daily_score >= 0 ? palette.signalPos : palette.signalNeg,
    }));

    priceSeries.setData(priceData);
    stratSeries.setData(stratData);
    benchSeries.setData(benchData);
    sentSeries.setData(sentData);

    const markers: SeriesMarker<Time>[] = result.trades.map((t) => {
      const isBuy = t.action === "BUY";
      return {
        time: t.trade_date as Time,
        position: isBuy ? "belowBar" : "aboveBar",
        color: isBuy ? palette.signalPos : palette.signalNeg,
        shape: isBuy ? "arrowUp" : "arrowDown",
        text: isBuy ? "▲ BUY" : "▼ EXIT",
      };
    });
    markersApiRef.current = createSeriesMarkers(priceSeries, markers);

    topChart.timeScale().fitContent();
    bottomChart.timeScale().fitContent();

    const priceByTime = new Map(priceData.map((d) => [String(d.time), d.value]));
    const stratByTime = new Map(stratData.map((d) => [String(d.time), d.value]));

    const updateSplitMarker = () => {
      const coord = topChart.timeScale().timeToCoordinate(result.split_date as Time);
      const width = topEl.clientWidth;
      if (coord !== null && coord > 40 && coord < width - 90) {
        setSplitCoord(coord);
      } else {
        setSplitCoord(null);
      }
    };
    updateSplitMarker();

    let syncingRange = false;
    let syncingCrosshair = false;

    const unsubTopRange = topChart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
      if (syncingRange || !range) return;
      syncingRange = true;
      bottomChart.timeScale().setVisibleLogicalRange(range);
      syncingRange = false;
      updateSplitMarker();
    });

    const unsubBottomRange = bottomChart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
      if (syncingRange || !range) return;
      syncingRange = true;
      topChart.timeScale().setVisibleLogicalRange(range);
      syncingRange = false;
      updateSplitMarker();
    });

    const unsubTopCross = topChart.subscribeCrosshairMove((param) => {
      if (syncingCrosshair) return;
      syncingCrosshair = true;
      if (param.time) {
        const val = stratByTime.get(String(param.time));
        if (val !== undefined) {
          bottomChart.setCrosshairPosition(val, param.time, stratSeries);
        }
      } else {
        bottomChart.clearCrosshairPosition();
      }
      syncingCrosshair = false;
    });

    const unsubBottomCross = bottomChart.subscribeCrosshairMove((param) => {
      if (syncingCrosshair) return;
      syncingCrosshair = true;
      if (param.time) {
        const val = priceByTime.get(String(param.time));
        if (val !== undefined) {
          topChart.setCrosshairPosition(val, param.time, priceSeries);
        }
      } else {
        topChart.clearCrosshairPosition();
      }
      syncingCrosshair = false;
    });

    const handleTopClick = (param: { time?: Time }) => {
      if (!param.time || result.trades.length === 0) return;
      const clickedDate = String(param.time);
      const clickedMs = Date.parse(clickedDate);
      // Match exact trade date or nearest trade marker within 3 calendar days.
      let best: TradeRecord | null = null;
      let bestDiff = Infinity;
      for (const tr of result.trades) {
        const diff = Math.abs(Date.parse(tr.trade_date) - clickedMs);
        if (tr.trade_date === clickedDate) {
          best = tr;
          break;
        }
        if (diff <= 3 * 24 * 60 * 60 * 1000 && diff < bestDiff) {
          best = tr;
          bestDiff = diff;
        }
      }
      if (best) {
        onInspectTrade(best, null);
      }
    };
    topChart.subscribeClick(handleTopClick);

    const observer = new ResizeObserver(() => {
      if (!topEl || !bottomEl) return;
      topChart.applyOptions({ width: topEl.clientWidth });
      bottomChart.applyOptions({ width: bottomEl.clientWidth });
      updateSplitMarker();
    });
    observer.observe(stackEl);

    return () => {
      void unsubTopRange;
      void unsubBottomRange;
      void unsubTopCross;
      void unsubBottomCross;
      topChart.unsubscribeClick(handleTopClick);
      observer.disconnect();
      markersApiRef.current?.detach();
      topChart.remove();
      bottomChart.remove();
      topChartRef.current = null;
      bottomChartRef.current = null;
    };
  }, [result, theme, palette, viewMode, onInspectTrade]);

  return (
    <section className="qs-card" style={{ padding: "18px 20px" }} aria-label="Price, equity, and sentiment chart">
      {/* Header Row */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 12,
          marginBottom: 14,
        }}
      >
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <h2 style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>
              {result.ticker} · Price, Execution Signals &amp; Equity
            </h2>
            <span className="tabular" style={{ fontSize: 12, color: "var(--text-muted)" }}>
              {result.start_date} → {result.end_date}
            </span>
            <button
              type="button"
              className="qs-badge"
              style={{ cursor: "pointer" }}
              onClick={(e) => {
                const latestTrade =
                  result.trades.length > 0 ? result.trades[result.trades.length - 1] : null;
                if (latestTrade) {
                  onInspectTrade(latestTrade, e.currentTarget);
                } else {
                  setAuditHintOpen((prev) => !prev);
                }
              }}
              aria-label="Inspect zero look-ahead Open[t+1] execution proof"
            >
              <ShieldCheck size={12} aria-hidden="true" />
              <span>All trades executed at Open[t+1]</span>
            </button>
          </div>
          {auditHintOpen && result.trades.length === 0 && (
            <div style={{ marginTop: 6, fontSize: 12, color: "var(--text-muted)" }}>
              Every signal evaluated at bar t close queues strictly for Open[t+1] execution; no trades fired in this window.
            </div>
          )}
          <div
            className="tabular"
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: 14,
              marginTop: 6,
              fontSize: 12,
              color: "var(--text-muted)",
            }}
          >
            <span>
              <strong style={{ color: "var(--signal-pos)" }}>▲ BUY</strong> /{" "}
              <strong style={{ color: "var(--signal-neg)" }}>▼ EXIT</strong> at Open[t+1]
            </span>
            <span>
              <span style={{ color: "var(--signal-pos)" }}>━━</span> Strategy Equity
            </span>
            <span>
              <span style={{ color: "var(--text-secondary)" }}>╌╌</span> Buy &amp; Hold
            </span>
            <span>
              In-Sample {result.in_sample_return_pct >= 0 ? "+" : "−"}
              {Math.abs(result.in_sample_return_pct).toFixed(1)}% · Out-of-Sample{" "}
              {result.out_of_sample_return_pct >= 0 ? "+" : "−"}
              {Math.abs(result.out_of_sample_return_pct).toFixed(1)}%
            </span>
          </div>
        </div>

        <div role="group" aria-label="Visualization mode" className="qs-segmented">
          <button
            type="button"
            className="qs-seg-btn"
            aria-pressed={viewMode === "chart"}
            onClick={() => setViewMode("chart")}
          >
            <BarChart2 size={14} aria-hidden="true" />
            <span>Chart View</span>
          </button>
          <button
            type="button"
            className="qs-seg-btn"
            aria-pressed={viewMode === "table"}
            onClick={() => setViewMode("table")}
          >
            <TableIcon size={14} aria-hidden="true" />
            <span>Table View</span>
          </button>
        </div>
      </div>

      {viewMode === "chart" ? (
        <div
          ref={stackRef}
          style={{ position: "relative", display: "flex", flexDirection: "column", gap: 10 }}
        >
          {splitCoord !== null && (
            <div
              aria-hidden="true"
              style={{
                position: "absolute",
                top: 0,
                bottom: 24,
                left: splitCoord,
                borderLeft: "1px dashed var(--border-strong)",
                pointerEvents: "none",
                zIndex: 5,
              }}
            >
              <span
                className="qs-badge tabular"
                style={{
                  position: "absolute",
                  top: 6,
                  left: 6,
                  fontSize: 10,
                  background: "var(--bg-elevated)",
                }}
              >
                Split · {result.split_date}
              </span>
            </div>
          )}

          <div>
            <div style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 4 }}>
              Adjusted Close &amp; Next-Open Signals
            </div>
            <div ref={topContainerRef} style={{ width: "100%", height: 270 }} />
          </div>

          <div style={{ borderTop: "1px solid var(--border-subtle)", paddingTop: 10 }}>
            <div style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 4 }}>
              Strategy vs. Buy-and-Hold Equity &amp; Daily Net Sentiment Histogram
            </div>
            <div ref={bottomContainerRef} style={{ width: "100%", height: 240 }} />
          </div>
        </div>
      ) : (
        <TradeTableFallback
          ticker={result.ticker}
          trades={result.trades}
          series={result.series}
          onInspectTrade={onInspectTrade}
        />
      )}
    </section>
  );
};
