import type {
  BacktestRequest,
  BacktestResponse,
  ExplainRequest,
  ExplainResponse,
  HealthResponse,
  IngestRequest,
  IngestResponse,
  TickersResponse,
} from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const errBody = await response.json();
      if (errBody?.error?.message) {
        message = errBody.error.message;
      } else if (errBody?.detail) {
        message = String(errBody.detail);
      }
    } catch {
      // keep fallback status message
    }
    throw new Error(message);
  }

  return (await response.json()) as T;
}

export const apiClient = {
  getHealth: (): Promise<HealthResponse> => requestJson<HealthResponse>("/api/health"),

  getTickers: (): Promise<TickersResponse> => requestJson<TickersResponse>("/api/tickers"),

  runBacktest: (payload: BacktestRequest): Promise<BacktestResponse> =>
    requestJson<BacktestResponse>("/api/backtest", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runIngest: (payload: IngestRequest): Promise<IngestResponse> =>
    requestJson<IngestResponse>("/api/ingest", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  explainDate: (payload: ExplainRequest): Promise<ExplainResponse> =>
    requestJson<ExplainResponse>("/api/explain", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
