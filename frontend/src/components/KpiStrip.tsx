import React from "react";
import type { BacktestResponse } from "../types/api";

interface KpiStripProps {
  result: BacktestResponse;
  riskFreeRateAnnual: number;
}

function formatSignedPct(val: number): { symbol: string; text: string; isPositive: boolean } {
  const isPositive = val >= 0;
  const symbol = isPositive ? "▲" : "▼";
  const sign = isPositive ? "+" : "−";
  return {
    symbol,
    text: `${symbol} ${sign}${Math.abs(val).toFixed(2)}%`,
    isPositive,
  };
}

export const KpiStrip: React.FC<KpiStripProps> = ({ result, riskFreeRateAnnual }) => {
  const stratFmt = formatSignedPct(result.strategy_return_pct);
  const alphaFmt = formatSignedPct(result.alpha_vs_benchmark_pct);
  const sharpePos = result.sharpe_ratio >= 0;

  return (
    <section aria-label="Backtest performance indicators" className="qs-grid-kpi">
      {/* Card 1: Net Strategy Return */}
      <article
        className="qs-card"
        style={{ padding: "18px 20px" }}
        aria-label={`Net strategy return ${stratFmt.text}, benchmark return ${result.benchmark_return_pct.toFixed(2)} percent`}
      >
        <div style={{ fontSize: 12, color: "var(--text-muted)", fontWeight: 500 }}>
          Net Strategy Return
        </div>
        <div
          className="tabular"
          style={{
            marginTop: 6,
            fontSize: 26,
            fontWeight: 600,
            color: stratFmt.isPositive ? "var(--signal-pos)" : "var(--signal-neg)",
            letterSpacing: "-0.02em",
          }}
        >
          {stratFmt.text}
        </div>
        <div className="tabular" style={{ marginTop: 8, fontSize: 12, color: "var(--text-muted)" }}>
          <span
            style={{
              fontWeight: 600,
              color: alphaFmt.isPositive ? "var(--pos-pill-text)" : "var(--neg-pill-text)",
            }}
          >
            {alphaFmt.text} vs B&amp;H
          </span>
          {" · "}
          <span>
            B&amp;H {result.benchmark_return_pct >= 0 ? "+" : "−"}
            {Math.abs(result.benchmark_return_pct).toFixed(2)}%
          </span>
        </div>
      </article>

      {/* Card 2: Annualized Sharpe */}
      <article
        className="qs-card"
        style={{ padding: "18px 20px" }}
        aria-label={`Annualized Sharpe ratio ${result.sharpe_ratio.toFixed(2)}, ${result.closed_trades} closed trades`}
      >
        <div style={{ fontSize: 12, color: "var(--text-muted)", fontWeight: 500 }}>
          Annualized Sharpe
        </div>
        <div
          className="tabular"
          style={{
            marginTop: 6,
            fontSize: 26,
            fontWeight: 600,
            color: sharpePos ? "var(--signal-pos)" : "var(--signal-neg)",
            letterSpacing: "-0.02em",
          }}
        >
          {sharpePos ? "▲ +" : "▼ −"}
          {Math.abs(result.sharpe_ratio).toFixed(2)}
        </div>
        <div className="tabular" style={{ marginTop: 8, fontSize: 12, color: "var(--text-muted)" }}>
          RF {(riskFreeRateAnnual * 100).toFixed(1)}% · {result.closed_trades} closed trade
          {result.closed_trades === 1 ? "" : "s"}
        </div>
      </article>

      {/* Card 3: Max Drawdown */}
      <article
        className="qs-card"
        style={{ padding: "18px 20px" }}
        aria-label={`Strategy max drawdown ${result.max_drawdown_pct.toFixed(2)} percent, benchmark max drawdown ${result.benchmark_max_drawdown_pct.toFixed(2)} percent`}
      >
        <div style={{ fontSize: 12, color: "var(--text-muted)", fontWeight: 500 }}>
          Max Drawdown
        </div>
        <div
          className="tabular"
          style={{
            marginTop: 6,
            fontSize: 26,
            fontWeight: 600,
            color: "var(--signal-neg)",
            letterSpacing: "-0.02em",
          }}
        >
          ▼ −{Math.abs(result.max_drawdown_pct).toFixed(2)}%
        </div>
        <div className="tabular" style={{ marginTop: 8, fontSize: 12, color: "var(--text-muted)" }}>
          B&amp;H DD −{Math.abs(result.benchmark_max_drawdown_pct).toFixed(2)}% · Fees $
          {result.total_fees_paid.toFixed(0)}
        </div>
      </article>

      {/* Card 4: Win Rate & Exposure */}
      <article
        className="qs-card"
        style={{ padding: "18px 20px" }}
        aria-label={`Win rate ${result.win_rate_pct.toFixed(1)} percent, exposure ${result.exposure_pct.toFixed(1)} percent`}
      >
        <div style={{ fontSize: 12, color: "var(--text-muted)", fontWeight: 500 }}>
          Win Rate &amp; Exposure
        </div>
        <div
          className="tabular"
          style={{
            marginTop: 6,
            fontSize: 26,
            fontWeight: 600,
            color: "var(--text-primary)",
            letterSpacing: "-0.02em",
          }}
        >
          {result.win_rate_pct.toFixed(1)}%
        </div>
        <div className="tabular" style={{ marginTop: 8, fontSize: 12, color: "var(--text-muted)" }}>
          PF {result.profit_factor !== null ? result.profit_factor.toFixed(2) : "—"} ·{" "}
          {result.exposure_pct.toFixed(1)}% invested
        </div>
      </article>
    </section>
  );
};
