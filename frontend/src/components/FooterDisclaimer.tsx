import React from "react";

export const FooterDisclaimer: React.FC = () => {
  return (
    <footer
      style={{
        borderTop: "1px solid var(--border-subtle)",
        padding: "16px 24px",
        marginTop: 12,
        textAlign: "center",
        fontSize: 12,
        color: "var(--text-muted)",
      }}
    >
      Research &amp; educational use only. Past simulated performance does not predict future
      returns. Sentiment association does not prove price causation. Curated large-cap tickers
      carry survivorship &amp; selection bias.
    </footer>
  );
};
