import React from "react";
import { SlidersHorizontal } from "lucide-react";
import type { AggregationMode, BacktestRequest } from "../types/api";

interface StrategyInspectorProps {
  params: BacktestRequest;
  loading: boolean;
  onChange: (next: BacktestRequest) => void;
  onApply: () => void;
}

export const StrategyInspector: React.FC<StrategyInspectorProps> = ({
  params,
  loading,
  onChange,
  onApply,
}) => {
  const update = <K extends keyof BacktestRequest>(key: K, value: BacktestRequest[K]) => {
    onChange({ ...params, [key]: value });
  };

  return (
    <details className="qs-card" style={{ padding: "14px 18px" }}>
      <summary
        style={{
          cursor: "pointer",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          fontSize: 14,
          fontWeight: 600,
          color: "var(--text-primary)",
          listStyle: "none",
        }}
      >
        <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
          <SlidersHorizontal size={15} style={{ color: "var(--text-secondary)" }} aria-hidden="true" />
          <span>Strategy Inspector &amp; Signal Parameters</span>
        </span>
        <span className="tabular" style={{ fontSize: 12, color: "var(--text-muted)", fontWeight: 400 }}>
          Buy ≥ {params.buy_threshold.toFixed(2)} · Sell ≤ {params.sell_threshold.toFixed(2)} · SMA{" "}
          {params.fast_window}/{params.slow_window}
        </span>
      </summary>

      <div
        style={{
          marginTop: 16,
          paddingTop: 16,
          borderTop: "1px solid var(--border-subtle)",
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
          gap: 16,
        }}
      >
        <label style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12 }}>
          <span style={{ display: "flex", justifyContent: "space-between", color: "var(--text-secondary)" }}>
            <span>Buy Threshold</span>
            <strong className="tabular">{params.buy_threshold.toFixed(2)}</strong>
          </span>
          <input
            type="range"
            min={0.05}
            max={0.80}
            step={0.05}
            value={params.buy_threshold}
            onChange={(e) => update("buy_threshold", parseFloat(e.target.value))}
          />
        </label>

        <label style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12 }}>
          <span style={{ display: "flex", justifyContent: "space-between", color: "var(--text-secondary)" }}>
            <span>Sell Threshold</span>
            <strong className="tabular">{params.sell_threshold.toFixed(2)}</strong>
          </span>
          <input
            type="range"
            min={-0.80}
            max={0.10}
            step={0.05}
            value={params.sell_threshold}
            onChange={(e) => update("sell_threshold", parseFloat(e.target.value))}
          />
        </label>

        <label style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12 }}>
          <span style={{ display: "flex", justifyContent: "space-between", color: "var(--text-secondary)" }}>
            <span>Fast SMA Window (days)</span>
            <strong className="tabular">{params.fast_window}d</strong>
          </span>
          <input
            type="range"
            min={1}
            max={10}
            step={1}
            value={params.fast_window}
            onChange={(e) => update("fast_window", parseInt(e.target.value, 10))}
          />
        </label>

        <label style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12 }}>
          <span style={{ display: "flex", justifyContent: "space-between", color: "var(--text-secondary)" }}>
            <span>Slow SMA Window (days)</span>
            <strong className="tabular">{params.slow_window}d</strong>
          </span>
          <input
            type="range"
            min={5}
            max={30}
            step={1}
            value={params.slow_window}
            onChange={(e) => update("slow_window", parseInt(e.target.value, 10))}
          />
        </label>

        <label style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12 }}>
          <span style={{ color: "var(--text-secondary)" }}>Aggregation Mode</span>
          <select
            className="qs-select"
            value={params.aggregation_mode}
            onChange={(e) => update("aggregation_mode", e.target.value as AggregationMode)}
          >
            <option value="intensity_weighted">Intensity-Weighted (1 − P(neu))</option>
            <option value="simple_mean">Simple Mean</option>
          </select>
        </label>

        <label style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12 }}>
          <span style={{ display: "flex", justifyContent: "space-between", color: "var(--text-secondary)" }}>
            <span>Min Headlines / Day</span>
            <strong className="tabular">{params.min_articles}</strong>
          </span>
          <input
            type="range"
            min={1}
            max={5}
            step={1}
            value={params.min_articles}
            onChange={(e) => update("min_articles", parseInt(e.target.value, 10))}
          />
        </label>

        <label style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12 }}>
          <span style={{ display: "flex", justifyContent: "space-between", color: "var(--text-secondary)" }}>
            <span>Anomaly Delta Threshold</span>
            <strong className="tabular">{params.anomaly_delta_threshold.toFixed(2)}</strong>
          </span>
          <input
            type="range"
            min={0.20}
            max={0.80}
            step={0.05}
            value={params.anomaly_delta_threshold}
            onChange={(e) => update("anomaly_delta_threshold", parseFloat(e.target.value))}
          />
        </label>

        <label style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12 }}>
          <span style={{ display: "flex", justifyContent: "space-between", color: "var(--text-secondary)" }}>
            <span>In-Sample Split (%)</span>
            <strong className="tabular">{Math.round(params.train_split_pct * 100)}%</strong>
          </span>
          <input
            type="range"
            min={0.50}
            max={0.90}
            step={0.05}
            value={params.train_split_pct}
            onChange={(e) => update("train_split_pct", parseFloat(e.target.value))}
          />
        </label>

        <label style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12 }}>
          <span style={{ color: "var(--text-secondary)" }}>Risk-Free Rate (% Annual)</span>
          <input
            type="number"
            className="qs-input tabular"
            min={0}
            max={20}
            step={0.25}
            value={Number((params.risk_free_rate_annual * 100).toFixed(2))}
            onChange={(e) => {
              const val = parseFloat(e.target.value);
              update("risk_free_rate_annual", Number.isFinite(val) ? val / 100 : 0.04);
            }}
          />
        </label>

        <label style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12 }}>
          <span style={{ color: "var(--text-secondary)" }}>Custom Slippage Override (bps)</span>
          <input
            type="number"
            className="qs-input tabular"
            placeholder="Preset default"
            min={0}
            max={200}
            step={0.5}
            value={params.custom_slippage_bps ?? ""}
            onChange={(e) => {
              const raw = e.target.value.trim();
              update("custom_slippage_bps", raw === "" ? null : parseFloat(raw));
            }}
          />
        </label>

        <label
          style={{
            display: "flex",
            alignItems: "center",
            gap: 8,
            fontSize: 13,
            color: "var(--text-secondary)",
            alignSelf: "end",
            paddingBottom: 6,
          }}
        >
          <input
            type="checkbox"
            checked={params.use_crossover_confirm}
            onChange={(e) => update("use_crossover_confirm", e.target.checked)}
          />
          <span>Require Fast/Slow SMA Crossover</span>
        </label>
      </div>

      <div style={{ marginTop: 16, display: "flex", justifyContent: "flex-end" }}>
        <button
          type="button"
          className="qs-btn-primary"
          disabled={loading}
          onClick={onApply}
        >
          {loading ? "Running Backtest..." : "Apply & Rerun Backtest"}
        </button>
      </div>
    </details>
  );
};
