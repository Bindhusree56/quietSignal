# QuietSignal Always-On Engineering & Quantitative Rules

1. **Zero Look-Ahead Bias (Point-in-Time Alignment):**
   - Store every headline timestamp in ISO-8601 UTC (`published_at_utc`).
   - Convert to the asset's exchange timezone (`America/New_York` close `16:00`, `Asia/Kolkata` close `15:30`).
   - Any news published AT OR AFTER market close MUST roll forward to the NEXT valid trading session (`effective_trade_date`).

2. **Next-Open Execution:**
   - Signals evaluated at the close of bar `t` MUST execute exclusively at `Open[t+1]` with adverse slippage applied (`open * (1 + slip)` for buys, `open * (1 - slip)` for sells).
   - Never fill at `Close[t]`.

3. **Headline Deduplication:**
   - Cluster syndicated or duplicate headlines per ticker within a rolling 48-hour window using normalized SHA-256 hash (`SHA-256(ticker::normalized_title)`) and token-Jaccard similarity `>= 0.72`.
   - Keep 1 canonical row in `news_articles` and increment `syndication_count`.

4. **`yfinance` Resilience & OHLC Integrity:**
   - Always invoke `yf.download(..., auto_adjust=True, multi_level_index=False, progress=False, threads=False)` with exponential backoff on rate limits.
   - Validate OHLC integrity (`high >= max(open, close, low)` and `low <= min(open, close, low)`).
   - Never crash when Yahoo throttles or network fails; return a graceful warning and fall back to cached SQLite rows.

5. **FinBERT Sequence & Probability Safety:**
   - Respect the 512-token hard sequence limit via sliding-window chunking (`stride=128`) weighted by chunk token length.
   - Persist raw `p_positive`, `p_negative`, `p_neutral`, `net_score = p_positive - p_negative`, `confidence = max(probs)`, `was_chunked`, and `model_version`.

6. **Market Friction Reality:**
   - Support `us_retail` (0.0 bps buy, 0.3 bps sell, 5.0 bps slippage), `india_nse_delivery` (10.5 bps buy, 10.3 bps sell, 5.0 bps slippage reflecting 0.10% buy/sell STT + exchange/stamp buffer), and `zero_friction`.

7. **Statistical Honesty:**
   - Always compute `closed_trades`, `exposure_pct`, `profit_factor`, annualized Sharpe (using configurable risk-free rate), and benchmark max drawdown.
   - Emit `low_sample_warning: true` whenever `closed_trades < 15`.

8. **LLM Prompt-Injection Safety & Grounding:**
   - Wrap untrusted headlines inside `<UNTRUSTED_HEADLINES>...</UNTRUSTED_HEADLINES>`.
   - Prohibit causal claims beyond correlation.
   - Enforce strict JSON schema output with `cited_article_ids` validated strictly against supplied article IDs.
   - Cache grounded explanations in SQLite and fall back to a deterministic extractive summary when no LLM API key is configured.

9. **Dichromatic Non-Neon Inclusive UI (WCAG 2.2 SC 1.4.1):**
   - Use ONLY Cool Mineral Slate (~215 deg) and Soft Mineral Teal (~175 deg).
   - Zero neon glows and zero red/green traffic-light encodings.
   - Every directional signal MUST pair color with a non-color cue (`▲`/`+`/`"BUY"`/solid stroke vs `▼`/`−`/`"EXIT"`/dashed stroke).
