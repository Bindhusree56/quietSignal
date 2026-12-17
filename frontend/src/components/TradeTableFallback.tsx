import React, { useState } from "react";
import type { BacktestSeriesPoint, TradeRecord } from "../types/api";

interface TradeTableFallbackProps {
  ticker: string;
  trades: TradeRecord[];
  series: BacktestSeriesPoint[];
  onInspectTrade: (trade: TradeRecord, triggerEl?: HTMLElement | null) => void;
}

export const TradeTableFallback: React.FC<TradeTableFallbackProps> = ({
  ticker,
  trades,
  series,
  onInspectTrade,
}) => {
  const [tab, setTab] = useState<"trades" | "series">("trades");
  const recentSeries = [...series].reverse().slice(0, 60);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
        <div role="group" aria-label="Table dataset toggle" className="qs-segmented">
          <button
            type="button"
            className="qs-seg-btn"
            aria-pressed={tab === "trades"}
            onClick={() => setTab("trades")}
          >
            Executed Trades ({trades.length})
          </button>
          <button
            type="button"
            className="qs-seg-btn"
            aria-pressed={tab === "series"}
            onClick={() => setTab("series")}
          >
            Daily Series Snapshot (Latest 60)
          </button>
        </div>
        <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
          All signals execute strictly at Open[t+1]
        </span>
      </div>

      <div style={{ overflowX: "auto", border: "1px solid var(--border-subtle)", borderRadius: "var(--radius-pill)" }}>
        {tab === "trades" ? (
          <table className="tabular" style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
            <caption className="sr-only">
              Executed trades for {ticker} at next-open prices with market friction
            </caption>
            <thead>
              <tr style={{ background: "var(--bg-elevated)", borderBottom: "1px solid var(--border-subtle)" }}>
                <th scope="col" style={{ padding: "10px 14px", textAlign: "left", color: "var(--text-secondary)", fontWeight: 600 }}>
                  Date
                </th>
                <th scope="col" style={{ padding: "10px 14px", textAlign: "left", color: "var(--text-secondary)", fontWeight: 600 }}>
                  Action
                </th>
                <th scope="col" style={{ padding: "10px 14px", textAlign: "right", color: "var(--text-secondary)", fontWeight: 600 }}>
                  Fill Price
                </th>
                <th scope="col" style={{ padding: "10px 14px", textAlign: "right", color: "var(--text-secondary)", fontWeight: 600 }}>
                  Fee
                </th>
                <th scope="col" style={{ padding: "10px 14px", textAlign: "right", color: "var(--text-secondary)", fontWeight: 600 }}>
                  Return %
                </th>
                <th scope="col" style={{ padding: "10px 14px", textAlign: "right", color: "var(--text-secondary)", fontWeight: 600 }}>
                  PIT Proof
                </th>
              </tr>
            </thead>
            <tbody>
              {trades.length === 0 ? (
                <tr>
                  <td colSpan={6} style={{ padding: "20px 14px", textAlign: "center", color: "var(--text-muted)" }}>
                    No trades executed under current thresholds. Adjust buy/sell thresholds in Strategy Inspector.
                  </td>
                </tr>
              ) : (
                trades.map((tr, idx) => {
                  const isBuy = tr.action === "BUY";
                  const retPos = (tr.return_pct ?? 0) >= 0;
                  return (
                    <tr
                      key={`${tr.trade_date}-${tr.action}-${idx}`}
                      className="qs-table-row"
                    >
                      <td style={{ padding: "10px 14px", textAlign: "left" }}>{tr.trade_date}</td>
                      <td style={{ padding: "10px 14px", textAlign: "left" }}>
                        <span className={`qs-badge ${isBuy ? "qs-badge-pos" : "qs-badge-neg"}`}>
                          {isBuy ? "▲ BUY" : "▼ EXIT"}
                        </span>
                      </td>
                      <td style={{ padding: "10px 14px", textAlign: "right" }}>
                        {tr.fill_price.toFixed(2)}
                      </td>
                      <td style={{ padding: "10px 14px", textAlign: "right", color: "var(--text-secondary)" }}>
                        {tr.fee_paid.toFixed(2)}
                      </td>
                      <td
                        style={{
                          padding: "10px 14px",
                          textAlign: "right",
                          fontWeight: tr.return_pct === null ? 400 : 600,
                          color:
                            tr.return_pct === null
                              ? "var(--text-muted)"
                              : retPos
                                ? "var(--pos-pill-text)"
                                : "var(--neg-pill-text)",
                        }}
                      >
                        {tr.return_pct === null
                          ? "—"
                          : `${retPos ? "▲ +" : "▼ −"}${Math.abs(tr.return_pct).toFixed(2)}%`}
                      </td>
                      <td style={{ padding: "10px 14px", textAlign: "right" }}>
                        <button
                          type="button"
                          className="qs-btn-ghost"
                          style={{ padding: "3px 9px", fontSize: 11.5 }}
                          onClick={(e) => onInspectTrade(tr, e.currentTarget)}
                          aria-label={`Audit look-ahead proof for ${tr.action} on ${tr.trade_date}`}
                        >
                          Audit
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        ) : (
          <table className="tabular" style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
            <caption className="sr-only">
              Daily close price, strategy equity, benchmark equity, and sentiment score snapshot for {ticker}
            </caption>
            <thead>
              <tr style={{ background: "var(--bg-elevated)", borderBottom: "1px solid var(--border-subtle)" }}>
                <th scope="col" style={{ padding: "10px 14px", textAlign: "left", color: "var(--text-secondary)", fontWeight: 600 }}>Date</th>
                <th scope="col" style={{ padding: "10px 14px", textAlign: "right", color: "var(--text-secondary)", fontWeight: 600 }}>Close</th>
                <th scope="col" style={{ padding: "10px 14px", textAlign: "right", color: "var(--text-secondary)", fontWeight: 600 }}>Strategy Eq</th>
                <th scope="col" style={{ padding: "10px 14px", textAlign: "right", color: "var(--text-secondary)", fontWeight: 600 }}>Benchmark Eq</th>
                <th scope="col" style={{ padding: "10px 14px", textAlign: "right", color: "var(--text-secondary)", fontWeight: 600 }}>Net Score</th>
                <th scope="col" style={{ padding: "10px 14px", textAlign: "right", color: "var(--text-secondary)", fontWeight: 600 }}>Articles</th>
              </tr>
            </thead>
            <tbody>
              {recentSeries.map((pt) => {
                const pos = pt.daily_score >= 0;
                return (
                  <tr key={pt.trade_date} className="qs-table-row">
                    <td style={{ padding: "9px 14px", textAlign: "left" }}>{pt.trade_date}</td>
                    <td style={{ padding: "9px 14px", textAlign: "right" }}>{pt.close.toFixed(2)}</td>
                    <td style={{ padding: "9px 14px", textAlign: "right" }}>
                      {pt.strategy_equity.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                    </td>
                    <td style={{ padding: "9px 14px", textAlign: "right", color: "var(--text-secondary)" }}>
                      {pt.benchmark_equity.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                    </td>
                    <td
                      style={{
                        padding: "9px 14px",
                        textAlign: "right",
                        fontWeight: pt.article_count === 0 ? 400 : 600,
                        color:
                          pt.article_count === 0
                            ? "var(--text-muted)"
                            : pos
                              ? "var(--pos-pill-text)"
                              : "var(--neg-pill-text)",
                      }}
                    >
                      {pt.article_count === 0
                        ? "— NEUTRAL"
                        : `${pos ? "▲ +" : "▼ −"}${Math.abs(pt.daily_score).toFixed(2)}`}
                    </td>
                    <td style={{ padding: "9px 14px", textAlign: "right", color: "var(--text-muted)" }}>
                      {pt.article_count}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
};
