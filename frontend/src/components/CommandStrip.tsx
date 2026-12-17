import React, { useState } from "react";
import { RefreshCw, Sun, Moon } from "lucide-react";
import type { FrictionPreset, ThemeMode, WindowOption } from "../types/api";

interface CommandStripProps {
  ticker: string;
  quickTickers: string[];
  windowOption: WindowOption;
  frictionPreset: FrictionPreset;
  theme: ThemeMode;
  loading: boolean;
  ingesting: boolean;
  onSelectTicker: (ticker: string) => void;
  onSelectWindow: (window: WindowOption) => void;
  onSelectFriction: (preset: FrictionPreset) => void;
  onToggleTheme: () => void;
  onIngestRefresh: () => void;
}

const WINDOWS: WindowOption[] = ["6M", "1Y", "2Y"];

export const CommandStrip: React.FC<CommandStripProps> = ({
  ticker,
  quickTickers,
  windowOption,
  frictionPreset,
  theme,
  loading,
  ingesting,
  onSelectTicker,
  onSelectWindow,
  onSelectFriction,
  onToggleTheme,
  onIngestRefresh,
}) => {
  const [customInput, setCustomInput] = useState("");

  const handleCustomSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = customInput.trim().toUpperCase();
    if (!cleaned) return;
    onSelectTicker(cleaned);
    setCustomInput("");
  };

  return (
    <header
      style={{
        position: "sticky",
        top: 0,
        zIndex: 20,
        backgroundColor: "var(--bg-surface)",
        borderBottom: "1px solid var(--border-subtle)",
      }}
    >
      <div
        style={{
          maxWidth: 1320,
          margin: "0 auto",
          padding: "11px 24px",
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 12,
        }}
      >
        {/* Brand Monogram */}
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <svg
            width="26"
            height="26"
            viewBox="0 0 28 28"
            fill="none"
            aria-hidden="true"
            style={{ flexShrink: 0 }}
          >
            <rect
              x="1"
              y="1"
              width="26"
              height="26"
              rx="6"
              stroke="var(--border-subtle)"
              strokeWidth="1.25"
              fill="var(--bg-elevated)"
            />
            <path
              d="M6 17.5L10.5 13L14.5 15.5L21.5 9.5"
              stroke="var(--signal-pos)"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            <circle cx="21.5" cy="9.5" r="2" fill="var(--signal-pos)" />
          </svg>
          <div>
            <div style={{ fontSize: 15, fontWeight: 600, letterSpacing: "-0.01em", lineHeight: 1.2 }}>
              QuietSignal
            </div>
            <div style={{ fontSize: 11, color: "var(--text-muted)", lineHeight: 1.2 }}>
              Sentiment Backtester
            </div>
          </div>
        </div>

        {/* Light Segmented Ticker Control + Custom Symbol */}
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
          <div role="group" aria-label="Quick ticker selection" className="qs-segmented">
            {quickTickers.map((sym) => (
              <button
                key={sym}
                type="button"
                className="qs-seg-btn tabular"
                aria-pressed={ticker === sym}
                disabled={loading}
                onClick={() => onSelectTicker(sym)}
              >
                {sym}
              </button>
            ))}
          </div>

          <form onSubmit={handleCustomSubmit} style={{ display: "inline-flex", alignItems: "center" }}>
            <label htmlFor="qs-custom-ticker" className="sr-only">
              Custom ticker symbol
            </label>
            <input
              id="qs-custom-ticker"
              type="text"
              className="qs-input tabular"
              placeholder="Symbol (e.g. MSFT)"
              value={customInput}
              onChange={(e) => setCustomInput(e.target.value)}
              style={{ width: 132 }}
            />
          </form>
        </div>

        {/* Window, Friction, Theme & Ingest */}
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
          <div role="group" aria-label="Backtest window" className="qs-segmented">
            {WINDOWS.map((win) => (
              <button
                key={win}
                type="button"
                className="qs-seg-btn tabular"
                aria-pressed={windowOption === win}
                disabled={loading}
                onClick={() => onSelectWindow(win)}
                style={{ padding: "5px 10px" }}
              >
                {win}
              </button>
            ))}
          </div>

          <label htmlFor="qs-friction-select" className="sr-only">
            Market friction preset
          </label>
          <select
            id="qs-friction-select"
            className="qs-select"
            value={frictionPreset}
            disabled={loading}
            onChange={(e) => onSelectFriction(e.target.value as FrictionPreset)}
            aria-label="Market friction preset"
          >
            <option value="us_retail">US Retail</option>
            <option value="india_nse_delivery">India NSE STT (0.1%)</option>
            <option value="zero_friction">Zero Friction</option>
          </select>

          <button
            type="button"
            className="qs-btn-link"
            onClick={onToggleTheme}
            aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
          >
            {theme === "dark" ? <Sun size={15} aria-hidden="true" /> : <Moon size={15} aria-hidden="true" />}
            <span>{theme === "dark" ? "Light" : "Dark"}</span>
          </button>

          <button
            type="button"
            className="qs-btn-link"
            onClick={onIngestRefresh}
            disabled={ingesting || loading}
          >
            <RefreshCw size={14} aria-hidden="true" />
            <span>{ingesting ? "Syncing..." : "Ingest / Refresh"}</span>
          </button>
        </div>
      </div>
    </header>
  );
};
