import React from "react";
import type { BacktestResponse, FrictionPreset } from "../types/api";

interface AlphaErosionWaterfallProps {
  result: BacktestResponse;
  frictionPreset: FrictionPreset;
}

function fmtSignedPct(val: number, decimals = 2): string {
  const sign = val > 0 ? "+" : val < 0 ? "−" : "";
  return `${sign}${Math.abs(val).toFixed(decimals)}%`;
}

export const AlphaErosionWaterfall: React.FC<AlphaErosionWaterfallProps> = ({
  result,
  frictionPreset,
}) => {
  const e = result.alpha_erosion;
  const isIndiaStt = frictionPreset === "india_nse_delivery";
  const absTotalDrag = Math.abs(e.total_drag_pct);
  const scaleMax = Math.max(
    Math.abs(e.gross_return_pct),
    Math.abs(e.after_slippage_return_pct),
    Math.abs(e.net_return_pct),
    Math.abs(e.benchmark_net_return_pct),
    Math.abs(e.slippage_drag_pct) + Math.abs(e.tax_fee_drag_pct),
    1
  );

  const widthPct = (val: number) =>
    `${Math.min(100, Math.max(val === 0 ? 0 : 2, (Math.abs(val) / scaleMax) * 100))}%`;

  const benchPosPct = `${Math.min(
    98,
    Math.max(2, (Math.abs(e.benchmark_net_return_pct) / scaleMax) * 100)
  )}%`;

  const grossNonNeg = e.gross_return_pct >= 0;
  const netNonNeg = e.net_return_pct >= 0;

  return (
    <section
      className="qs-card"
      style={{ padding: "16px 20px" }}
      aria-label={`Alpha erosion waterfall: Gross return ${fmtSignedPct(e.gross_return_pct)}, slippage drag ${fmtSignedPct(e.slippage_drag_pct)}, taxes and fees drag ${fmtSignedPct(e.tax_fee_drag_pct)}, realistic net return ${fmtSignedPct(e.net_return_pct)}`}
    >
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 10,
          marginBottom: 12,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <h2 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>
            Alpha Erosion Waterfall
          </h2>
          <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
            Gross → Slippage → Taxes &amp; Fees → Realistic Net
          </span>
        </div>
        <span className="qs-badge tabular">{e.friction_label}</span>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 9 }}>
        {/* Stage 1: Gross Return */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "180px minmax(0, 1fr) 150px",
            alignItems: "center",
            gap: 12,
          }}
        >
          <div style={{ fontSize: 12.5, fontWeight: 500, color: "var(--text-primary)" }}>
            Gross Return
          </div>
          <div
            style={{
              height: 16,
              borderRadius: 4,
              background: "var(--bg-elevated)",
              position: "relative",
              overflow: "hidden",
            }}
          >
            <div
              style={{
                height: "100%",
                width: widthPct(e.gross_return_pct),
                background: grossNonNeg ? "var(--accent-primary)" : "transparent",
                border: grossNonNeg ? "none" : "1px dashed var(--signal-neg)",
                borderRadius: 4,
              }}
            />
          </div>
          <div
            className="tabular"
            style={{
              textAlign: "right",
              fontSize: 12.5,
              fontWeight: 600,
              color: grossNonNeg ? "var(--text-primary)" : "var(--signal-neg)",
            }}
          >
            {grossNonNeg ? "▲ " : "▼ "}
            {fmtSignedPct(e.gross_return_pct)}
          </div>
        </div>

        {/* Stage 2: Slippage Drag */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "180px minmax(0, 1fr) 150px",
            alignItems: "center",
            gap: 12,
          }}
        >
          <div style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
            − Slippage Drag
          </div>
          <div
            style={{
              height: 16,
              borderRadius: 4,
              background: "var(--bg-elevated)",
              position: "relative",
              overflow: "hidden",
            }}
          >
            <div
              style={{
                height: "100%",
                width: widthPct(e.slippage_drag_pct),
                border: "1px dashed var(--signal-neg)",
                background: "var(--neg-pill-bg)",
                borderRadius: 4,
              }}
            />
          </div>
          <div
            className="tabular"
            style={{
              textAlign: "right",
              fontSize: 12.5,
              color: e.slippage_drag_pct < 0 ? "var(--signal-neg)" : "var(--text-muted)",
            }}
          >
            {e.slippage_drag_pct < 0 ? `▼ −${Math.abs(e.slippage_drag_pct).toFixed(2)}%` : "— 0.00%"}
            <span style={{ color: "var(--text-muted)", fontSize: 11 }}>
              {" "}
              (${e.total_slippage_cost.toFixed(0)})
            </span>
          </div>
        </div>

        {/* Stage 3: Taxes & Fees */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "180px minmax(0, 1fr) 150px",
            alignItems: "center",
            gap: 12,
          }}
        >
          <div style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
            − Taxes &amp; Fees
            {isIndiaStt && (
              <span
                style={{
                  display: "block",
                  fontSize: 10.5,
                  color: "var(--text-muted)",
                }}
              >
                Includes 0.1% Buy + 0.1% Sell STT
              </span>
            )}
          </div>
          <div
            style={{
              height: 16,
              borderRadius: 4,
              background: "var(--bg-elevated)",
              position: "relative",
              overflow: "hidden",
            }}
          >
            <div
              style={{
                height: "100%",
                width: widthPct(e.tax_fee_drag_pct),
                border: "1px dashed var(--signal-neg)",
                backgroundImage:
                  "repeating-linear-gradient(45deg, transparent, transparent 4px, var(--neg-pill-bg) 4px, var(--neg-pill-bg) 8px)",
                borderRadius: 4,
              }}
            />
          </div>
          <div
            className="tabular"
            style={{
              textAlign: "right",
              fontSize: 12.5,
              color: e.tax_fee_drag_pct < 0 ? "var(--signal-neg)" : "var(--text-muted)",
            }}
          >
            {e.tax_fee_drag_pct < 0 ? `▼ −${Math.abs(e.tax_fee_drag_pct).toFixed(2)}%` : "— 0.00%"}
            <span style={{ color: "var(--text-muted)", fontSize: 11 }}>
              {" "}
              (${e.total_fees_paid.toFixed(0)})
            </span>
          </div>
        </div>

        {/* Stage 4: Realistic Net Return */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "180px minmax(0, 1fr) 150px",
            alignItems: "center",
            gap: 12,
            paddingTop: 6,
            borderTop: "1px solid var(--border-subtle)",
          }}
        >
          <div style={{ fontSize: 12.5, fontWeight: 600, color: "var(--text-primary)" }}>
            Realistic Net Return
          </div>
          <div
            style={{
              height: 16,
              borderRadius: 4,
              background: "var(--bg-elevated)",
              position: "relative",
              overflow: "visible",
            }}
          >
            <div
              style={{
                height: "100%",
                width: widthPct(e.net_return_pct),
                background: netNonNeg ? "var(--accent-primary)" : "var(--neg-pill-bg)",
                border: netNonNeg ? "none" : "1px dashed var(--signal-neg)",
                borderRadius: 4,
              }}
            />
            <div
              title={`Buy & Hold Net: ${fmtSignedPct(e.benchmark_net_return_pct)}`}
              aria-hidden="true"
              style={{
                position: "absolute",
                top: -3,
                bottom: -3,
                left: benchPosPct,
                borderLeft: "2px dotted var(--text-muted)",
              }}
            />
          </div>
          <div
            className="tabular"
            style={{
              textAlign: "right",
              fontSize: 13,
              fontWeight: 600,
              color: netNonNeg ? "var(--signal-pos)" : "var(--signal-neg)",
            }}
          >
            {netNonNeg ? "▲ " : "▼ "}
            {fmtSignedPct(e.net_return_pct)}
          </div>
        </div>
      </div>

      <div
        className="tabular"
        style={{
          marginTop: 10,
          paddingTop: 8,
          borderTop: "1px solid var(--border-subtle)",
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "space-between",
          gap: 8,
          fontSize: 12,
          color: "var(--text-muted)",
        }}
      >
        <span>
          Friction eroded {absTotalDrag.toFixed(2)} percentage points across{" "}
          {result.closed_trades} closed trade{result.closed_trades === 1 ? "" : "s"}.
        </span>
        <span>
          Dotted marker: Buy &amp; Hold Net {fmtSignedPct(e.benchmark_net_return_pct)}
        </span>
      </div>
    </section>
  );
};
