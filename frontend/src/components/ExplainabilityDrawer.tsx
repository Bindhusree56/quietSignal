import React, { useEffect, useRef } from "react";
import { ExternalLink, X } from "lucide-react";
import type { ExplainResponse } from "../types/api";

interface ExplainabilityDrawerProps {
  open: boolean;
  loading: boolean;
  error: string | null;
  data: ExplainResponse | null;
  exchangeTz: string;
  onClose: () => void;
}

function formatExchangeTime(utcIso: string, exchangeTz: string): string {
  try {
    const dt = new Date(utcIso);
    return new Intl.DateTimeFormat("en-US", {
      timeZone: exchangeTz,
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
      timeZoneName: "short",
    }).format(dt);
  } catch {
    return utcIso;
  }
}

export const ExplainabilityDrawer: React.FC<ExplainabilityDrawerProps> = ({
  open,
  loading,
  error,
  data,
  exchangeTz,
  onClose,
}) => {
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!open) return;
    closeBtnRef.current?.focus();

    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  if (!open) {
    return null;
  }

  const scoredArticles = (data?.articles ?? []).filter(
    (a) => a.p_positive !== null && a.p_neutral !== null && a.p_negative !== null
  );
  const avgPos =
    scoredArticles.length > 0
      ? scoredArticles.reduce((acc, a) => acc + (a.p_positive ?? 0), 0) / scoredArticles.length
      : 0;
  const avgNeu =
    scoredArticles.length > 0
      ? scoredArticles.reduce((acc, a) => acc + (a.p_neutral ?? 0), 0) / scoredArticles.length
      : 0;
  const avgNeg =
    scoredArticles.length > 0
      ? scoredArticles.reduce((acc, a) => acc + (a.p_negative ?? 0), 0) / scoredArticles.length
      : 0;

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 50,
        display: "flex",
        justifyContent: "flex-end",
        backgroundColor: "rgba(11, 15, 23, 0.55)",
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="qs-drawer-title"
        style={{
          width: "min(520px, 100vw)",
          height: "100%",
          background: "var(--bg-surface)",
          borderLeft: "1px solid var(--border-subtle)",
          padding: "22px 24px",
          overflowY: "auto",
          display: "flex",
          flexDirection: "column",
          gap: 18,
        }}
      >
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 12 }}>
          <div>
            <h2 id="qs-drawer-title" style={{ margin: 0, fontSize: 17, fontWeight: 600 }}>
              {data ? `${data.ticker} · ${data.trade_date}` : "Sentiment Explainability"}
            </h2>
            {data && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 8 }}>
                <span className={`qs-badge tabular ${data.delta_score >= 0 ? "qs-badge-pos" : "qs-badge-neg"}`}>
                  {data.delta_score >= 0 ? "▲ +" : "▼ −"}
                  {Math.abs(data.delta_score).toFixed(2)} Δ
                </span>
                <span className="qs-badge tabular">
                  Score {data.daily_score >= 0 ? "+" : "−"}
                  {Math.abs(data.daily_score).toFixed(2)}
                </span>
                <span className="qs-badge">Confidence: {data.confidence_label}</span>
                <span className="qs-badge tabular">{data.llm_model}</span>
                {data.cached && <span className="qs-badge">Cached</span>}
              </div>
            )}
          </div>

          <button
            ref={closeBtnRef}
            type="button"
            className="qs-btn-ghost"
            onClick={onClose}
            aria-label="Close explainability drawer"
            style={{ padding: "6px 8px" }}
          >
            <X size={16} aria-hidden="true" />
          </button>
        </div>

        {loading && (
          <div style={{ padding: "24px 0", fontSize: 13, color: "var(--text-secondary)" }}>
            Generating grounded sentiment summary from deduplicated headlines...
          </div>
        )}

        {error && (
          <div
            role="alert"
            style={{
              padding: 12,
              borderRadius: "var(--radius-pill)",
              border: "1px solid var(--warn-border)",
              background: "var(--warn-bg)",
              fontSize: 13,
              color: "var(--warn-text)",
            }}
          >
            {error}
          </div>
        )}

        {!loading && data && (
          <>
            {/* Grounded Summary */}
            <section
              style={{
                padding: 14,
                borderRadius: "var(--radius-pill)",
                background: "var(--bg-elevated)",
              }}
            >
              <div style={{ fontSize: 11, color: "var(--text-muted)", fontWeight: 600, marginBottom: 6 }}>
                GROUNDED SUMMARY
              </div>
              <p style={{ margin: 0, fontSize: 13.5, lineHeight: 1.55, color: "var(--text-primary)" }}>
                {data.summary_text}
              </p>
              {data.key_drivers.length > 0 && (
                <ul style={{ margin: "10px 0 0", paddingLeft: 18, fontSize: 12.5, color: "var(--text-secondary)" }}>
                  {data.key_drivers.map((drv, idx) => (
                    <li key={idx} style={{ marginBottom: 4 }}>
                      {drv}
                    </li>
                  ))}
                </ul>
              )}
            </section>

            {/* FinBERT Probability Decomposition */}
            <section
              style={{
                paddingTop: 14,
                borderTop: "1px solid var(--border-subtle)",
              }}
            >
              <div style={{ fontSize: 11, color: "var(--text-muted)", fontWeight: 600, marginBottom: 10 }}>
                FINBERT PROBABILITY DECOMPOSITION (MEAN ACROSS SESSION)
              </div>

              {[
                { label: "▲ Positive P(pos)", value: avgPos, color: "var(--signal-pos)" },
                { label: "— Neutral P(neu)", value: avgNeu, color: "var(--text-muted)" },
                { label: "▼ Negative P(neg)", value: avgNeg, color: "var(--signal-neg)" },
              ].map((bar) => (
                <div key={bar.label} style={{ marginBottom: 9 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginBottom: 4 }}>
                    <span style={{ color: "var(--text-secondary)" }}>{bar.label}</span>
                    <span className="tabular" style={{ color: "var(--text-primary)", fontWeight: 500 }}>
                      {(bar.value * 100).toFixed(1)}%
                    </span>
                  </div>
                  <div
                    style={{
                      height: 6,
                      width: "100%",
                      borderRadius: 999,
                      background: "var(--bg-elevated)",
                      overflow: "hidden",
                    }}
                  >
                    <div
                      style={{
                        height: "100%",
                        width: `${Math.min(100, Math.max(0, bar.value * 100))}%`,
                        background: bar.color,
                        borderRadius: 999,
                      }}
                    />
                  </div>
                </div>
              ))}
            </section>

            {/* Deduplicated Source Headlines */}
            <section
              style={{
                display: "flex",
                flexDirection: "column",
                paddingTop: 14,
                borderTop: "1px solid var(--border-subtle)",
              }}
            >
              <div style={{ fontSize: 11, color: "var(--text-muted)", fontWeight: 600, marginBottom: 8 }}>
                DEDUPLICATED SOURCE HEADLINES ({data.articles.length})
              </div>

              {data.articles.length === 0 ? (
                <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
                  No headlines mapped to this session.
                </div>
              ) : (
                data.articles.map((art) => {
                  const net = art.net_score ?? 0;
                  const isPos = net >= 0;
                  return (
                    <article
                      key={art.id}
                      style={{
                        padding: "11px 0",
                        borderBottom: "1px solid var(--border-subtle)",
                        display: "flex",
                        flexDirection: "column",
                        gap: 6,
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                        <div style={{ fontSize: 13, fontWeight: 500, color: "var(--text-primary)", lineHeight: 1.4 }}>
                          {art.title}
                        </div>
                        {art.url && (
                          <a
                            href={art.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            aria-label={`Open source article: ${art.title}`}
                            style={{ color: "var(--text-secondary)", flexShrink: 0 }}
                          >
                            <ExternalLink size={14} aria-hidden="true" />
                          </a>
                        )}
                      </div>

                      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8, fontSize: 11.5 }}>
                        <span className={`qs-badge tabular ${isPos ? "qs-badge-pos" : "qs-badge-neg"}`}>
                          {isPos ? "▲ +" : "▼ −"}
                          {Math.abs(net).toFixed(2)}
                        </span>
                        <span className="tabular" style={{ color: "var(--text-muted)" }}>
                          {art.source_domain ?? art.provider} · {formatExchangeTime(art.published_at_utc, exchangeTz)}
                          {art.syndication_count > 1 ? ` · Syndicated ×${art.syndication_count}` : ""}
                        </span>
                      </div>
                    </article>
                  );
                })
              )}
            </section>

            {/* Methodological Guardrail */}
            <div
              style={{
                marginTop: "auto",
                padding: "10px 12px",
                borderRadius: "var(--radius-pill)",
                background: "var(--warn-bg)",
                border: "1px solid var(--warn-border)",
                fontSize: 12,
                color: "var(--warn-text)",
              }}
            >
              <strong>Correlation ≠ Causation:</strong> Headline sentiment shifts reflect concurrent
              or pre-session media framing mapped to Point-in-Time trading bars and do not prove
              price causation.
            </div>
          </>
        )}
      </div>
    </div>
  );
};
