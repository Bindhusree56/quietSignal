import React from "react";
import { ChevronRight } from "lucide-react";
import type { AnomalySummary } from "../types/api";

interface ExplainabilityTimelineProps {
  anomalies: AnomalySummary[];
  selectedDate: string | null;
  onSelectAnomaly: (anomaly: AnomalySummary, triggerEl: HTMLButtonElement) => void;
}

export const ExplainabilityTimeline: React.FC<ExplainabilityTimelineProps> = ({
  anomalies,
  selectedDate,
  onSelectAnomaly,
}) => {
  return (
    <aside
      className="qs-card"
      style={{ display: "flex", flexDirection: "column", overflow: "hidden" }}
      aria-label="Explainability timeline of sentiment shifts"
    >
      <div
        style={{
          padding: "16px 18px 12px",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 8,
        }}
      >
        <div>
          <h2 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>Explainability Timeline</h2>
          <p style={{ margin: "2px 0 0", fontSize: 12, color: "var(--text-muted)" }}>
            High-delta sentiment shifts (|Δ| ≥ threshold)
          </p>
        </div>
        <span className="qs-badge tabular">{anomalies.length} days</span>
      </div>

      {anomalies.length === 0 ? (
        <div
          style={{
            margin: "0 18px 18px",
            padding: "20px 12px",
            textAlign: "center",
            borderRadius: "var(--radius-pill)",
            border: "1px dashed var(--border-subtle)",
            fontSize: 13,
            color: "var(--text-muted)",
          }}
        >
          No sentiment anomalies crossed the current delta threshold. Lower the threshold in Strategy Inspector to inspect quieter shifts.
        </div>
      ) : (
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            maxHeight: 540,
            overflowY: "auto",
            borderBottom: "1px solid var(--border-subtle)",
          }}
        >
          {anomalies.map((item) => {
            const isPos = item.delta_score >= 0;
            const isSelected = selectedDate === item.trade_date;
            return (
              <button
                key={item.trade_date}
                type="button"
                className={`qs-timeline-item${isSelected ? " is-selected" : ""}`}
                onClick={(e) => onSelectAnomaly(item, e.currentTarget)}
              >
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
                  <span className="tabular" style={{ fontSize: 12.5, fontWeight: 600 }}>
                    {item.trade_date}
                  </span>
                  <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                    <span className={`qs-badge tabular ${isPos ? "qs-badge-pos" : "qs-badge-neg"}`}>
                      {isPos ? "▲ +" : "▼ −"}
                      {Math.abs(item.delta_score).toFixed(2)} Δ
                    </span>
                    <ChevronRight size={14} style={{ color: "var(--text-muted)" }} aria-hidden="true" />
                  </div>
                </div>

                <div
                  className="tabular"
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    fontSize: 11.5,
                    color: "var(--text-muted)",
                  }}
                >
                  <span>
                    Score {item.daily_score >= 0 ? "+" : "−"}
                    {Math.abs(item.daily_score).toFixed(2)}
                  </span>
                  <span>
                    {item.article_count} article{item.article_count === 1 ? "" : "s"}
                  </span>
                </div>

                <div
                  style={{
                    fontSize: 12.5,
                    color: item.summary_text ? "var(--text-secondary)" : "var(--text-muted)",
                    lineHeight: 1.45,
                    display: "-webkit-box",
                    WebkitLineClamp: 2,
                    WebkitBoxOrient: "vertical",
                    overflow: "hidden",
                  }}
                >
                  {item.summary_text ?? "Click to generate grounded summary"}
                </div>
              </button>
            );
          })}
        </div>
      )}
    </aside>
  );
};
