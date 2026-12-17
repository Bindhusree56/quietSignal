import React from "react";
import { AlertTriangle, X } from "lucide-react";

export interface BannerNotice {
  id: string;
  label: string;
  message: string;
}

interface StatusBannerProps {
  notices: BannerNotice[];
  onDismiss: (id: string) => void;
}

export const StatusBanner: React.FC<StatusBannerProps> = ({ notices, onDismiss }) => {
  if (notices.length === 0) {
    return null;
  }

  return (
    <section
      aria-label="System and methodological notices"
      style={{ display: "flex", flexDirection: "column", gap: 8 }}
    >
      {notices.map((notice) => (
        <div
          key={notice.id}
          role="status"
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 12,
            padding: "10px 14px",
            borderRadius: "var(--radius-pill)",
            background: "var(--warn-bg)",
            border: "1px solid var(--warn-border)",
            fontSize: 13,
            color: "var(--warn-text)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <AlertTriangle size={15} style={{ flexShrink: 0 }} aria-hidden="true" />
            <span style={{ fontWeight: 600 }}>{notice.label}:</span>
            <span>{notice.message}</span>
          </div>
          <button
            type="button"
            onClick={() => onDismiss(notice.id)}
            aria-label={`Dismiss ${notice.label} notice`}
            style={{
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              padding: 4,
              border: "none",
              borderRadius: 4,
              background: "transparent",
              color: "var(--warn-text)",
              cursor: "pointer",
            }}
          >
            <X size={14} aria-hidden="true" />
          </button>
        </div>
      ))}
    </section>
  );
};
