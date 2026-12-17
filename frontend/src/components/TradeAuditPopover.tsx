import React, { useEffect, useRef } from "react";
import { Check, Clock, ShieldCheck, X } from "lucide-react";
import type { TradeRecord } from "../types/api";

interface TradeAuditPopoverProps {
  ticker: string;
  trade: TradeRecord | null;
  onClose: () => void;
}

export const TradeAuditPopover: React.FC<TradeAuditPopoverProps> = ({
  ticker,
  trade,
  onClose,
}) => {
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!trade) return;
    closeBtnRef.current?.focus();

    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [trade, onClose]);

  if (!trade) {
    return null;
  }

  const audit = trade.pit_audit;
  const isBuy = trade.action === "BUY";

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 60,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 16,
        backgroundColor: "rgba(11, 15, 23, 0.58)",
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="qs-pit-audit-title"
        className="qs-card"
        style={{
          width: "min(560px, 100%)",
          maxHeight: "90vh",
          overflowY: "auto",
          padding: "20px 22px",
          display: "flex",
          flexDirection: "column",
          gap: 16,
        }}
      >
        {/* Header */}
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 12 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <h2 id="qs-pit-audit-title" style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>
                {ticker} · Zero Look-Ahead Proof
              </h2>
              <span className={`qs-badge ${isBuy ? "qs-badge-pos" : "qs-badge-neg"}`}>
                {isBuy ? "▲ BUY" : "▼ EXIT"}
              </span>
            </div>
            <div style={{ marginTop: 8, display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
              <span
                className="qs-badge tabular"
                style={{
                  background: "var(--accent-dim)",
                  color: "var(--accent-primary)",
                  border: "1px solid var(--border-strong)",
                }}
              >
                <Check size={12} aria-hidden="true" />
                <span>
                  {audit.look_ahead_gap_verified
                    ? "✓ Zero Look-Ahead Verified"
                    : "Look-Ahead Check"}
                </span>
              </span>
              <span className="tabular" style={{ fontSize: 12, color: "var(--text-muted)" }}>
                Signal {audit.signal_date} → Fill {audit.execution_date}
              </span>
            </div>
          </div>

          <button
            ref={closeBtnRef}
            type="button"
            className="qs-btn-ghost"
            onClick={onClose}
            aria-label="Close zero look-ahead proof dialog"
            style={{ padding: "6px 8px" }}
          >
            <X size={16} aria-hidden="true" />
          </button>
        </div>

        {/* 3-Step Proof Timeline */}
        <ol
          style={{
            margin: 0,
            padding: 0,
            listStyle: "none",
            display: "flex",
            flexDirection: "column",
            gap: 12,
          }}
        >
          {/* Step 1: News Published */}
          <li
            style={{
              padding: "12px 14px",
              borderRadius: "var(--radius-pill)",
              border: "1px solid var(--border-subtle)",
              background: "var(--bg-elevated)",
              display: "flex",
              flexDirection: "column",
              gap: 6,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
              <span style={{ fontSize: 12, fontWeight: 600, color: "var(--text-primary)", display: "inline-flex", alignItems: "center", gap: 6 }}>
                <Clock size={13} aria-hidden="true" />
                <span>Step 1 · News Published (UTC → Exchange Local)</span>
              </span>
              {audit.rolled_over_after_hours && (
                <span className="qs-badge qs-badge-neg">After-Hours Rollover</span>
              )}
            </div>
            {audit.published_at_utc ? (
              <div className="tabular" style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                UTC: {audit.published_at_utc} → Local:{" "}
                <strong>{audit.published_at_local ?? "—"}</strong>
              </div>
            ) : (
              <div style={{ fontSize: 12.5, color: "var(--text-muted)" }}>
                Triggered via rolling SMA carryover from prior scored sessions.
              </div>
            )}
            <div className="tabular" style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
              Effective PIT Session Date: {audit.effective_trade_date}
            </div>
          </li>

          {/* Step 2: Market Cutoff & Signal */}
          <li
            style={{
              padding: "12px 14px",
              borderRadius: "var(--radius-pill)",
              border: "1px solid var(--border-subtle)",
              background: "var(--bg-elevated)",
              display: "flex",
              flexDirection: "column",
              gap: 6,
            }}
          >
            <div style={{ fontSize: 12, fontWeight: 600, color: "var(--text-primary)" }}>
              Step 2 · Market Cutoff &amp; Signal Evaluation
            </div>
            <div className="tabular" style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
              Cutoff: <strong>{audit.exchange_close_cutoff}</strong> · Signal Date:{" "}
              <strong>{audit.signal_date}</strong>
            </div>
            <div className="tabular" style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
              Fast SMA ({audit.signal_sma_fast.toFixed(3)}) {isBuy ? "≥" : "≤"} Threshold (
              {audit.signal_threshold.toFixed(2)})
            </div>
            {audit.trigger_headline_title && (
              <blockquote
                style={{
                  margin: "4px 0 0",
                  padding: "6px 10px",
                  borderLeft: "2px solid var(--border-strong)",
                  fontSize: 12,
                  color: "var(--text-secondary)",
                }}
              >
                “{audit.trigger_headline_title}”{" "}
                {audit.trigger_headline_id !== null && (
                  <span className="tabular" style={{ color: "var(--text-muted)" }}>
                    (#{audit.trigger_headline_id})
                  </span>
                )}
              </blockquote>
            )}
          </li>

          {/* Step 3: Executed Next Open */}
          <li
            style={{
              padding: "12px 14px",
              borderRadius: "var(--radius-pill)",
              border: "1px solid var(--border-subtle)",
              background: "var(--bg-elevated)",
              display: "flex",
              flexDirection: "column",
              gap: 6,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
              <span style={{ fontSize: 12, fontWeight: 600, color: "var(--text-primary)", display: "inline-flex", alignItems: "center", gap: 6 }}>
                <ShieldCheck size={14} aria-hidden="true" />
                <span>Step 3 · Executed at Open[t+1]</span>
              </span>
              <span className="tabular" style={{ fontSize: 12, color: "var(--text-muted)" }}>
                {audit.execution_date}
              </span>
            </div>
            <div className="tabular" style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
              Raw Open[t+1]: <strong>{audit.execution_open_price.toFixed(2)}</strong> → Slipped Fill:{" "}
              <strong>{audit.execution_fill_price.toFixed(2)}</strong> · Fee:{" "}
              <strong>{trade.fee_paid.toFixed(2)}</strong>
            </div>
            {trade.return_pct !== null && (
              <div className="tabular" style={{ fontSize: 12, color: "var(--text-muted)" }}>
                Closed Trade Net Return:{" "}
                <strong
                  style={{
                    color: trade.return_pct >= 0 ? "var(--pos-pill-text)" : "var(--neg-pill-text)",
                  }}
                >
                  {trade.return_pct >= 0 ? "▲ +" : "▼ −"}
                  {Math.abs(trade.return_pct).toFixed(2)}%
                </strong>
              </div>
            )}
          </li>
        </ol>
      </div>
    </div>
  );
};
