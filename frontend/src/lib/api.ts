import type {
  BondDetail,
  CompareResponse,
  Country,
  CurveEvolutionResponse,
  CurveResponse,
  LadderResponse,
  MetaResponse,
  SearchResult,
  SpreadResponse,
} from "../types";
import { downloadStaticCsv, staticApi } from "./staticApi";

const API_BASE = import.meta.env.VITE_API_BASE ?? "";
export const IS_STATIC_MODE = import.meta.env.VITE_STATIC_MODE === "true";

function authHeaders(): HeadersInit {
  const initData = window.Telegram?.WebApp?.initData;
  return initData ? { "X-Telegram-Init-Data": initData } : {};
}

async function get<T>(
  path: string,
  params?: Record<string, string | number | undefined>,
): Promise<T> {
  const url = new URL(`${API_BASE}${path}`, window.location.origin);
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== "") url.searchParams.set(key, String(value));
    }
  }
  const response = await fetch(url.toString(), { headers: authHeaders() });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = body.detail ?? detail;
    } catch {
      // ignore
    }
    throw new Error(`${response.status} ${detail}`);
  }
  return (await response.json()) as T;
}

const serverApi = {
  countries: () => get<Country[]>("/api/countries"),
  ladder: (params: {
    date: string;
    countries: string;
    maturity_min: number;
    maturity_max: number;
  }) => get<LadderResponse>("/api/ladder", params),
  bond: (isin: string, range: string) =>
    get<BondDetail>(`/api/bonds/${encodeURIComponent(isin)}`, { range }),
  curve: (countries: string, date = "today") =>
    get<CurveResponse>("/api/curve", { countries, date }),
  curveEvolution: (country: string, periods: string) =>
    get<CurveEvolutionResponse>("/api/curve-evolution", { country, periods }),
  compare: (countries: string, tenor: number, range: string, base = "DE") =>
    get<CompareResponse>("/api/compare", { countries, tenor, range, base }),
  spreads: (base: string, tenor: number, date = "today") =>
    get<SpreadResponse>("/api/spreads", { base, tenor, date }),
  search: (q: string) => get<SearchResult[]>("/api/search", { q }),
  meta: () => get<MetaResponse>("/api/meta"),
};

export const api = IS_STATIC_MODE ? staticApi : serverApi;

export function exportUrl(params: {
  date: string;
  countries: string;
  maturity_min: number;
  maturity_max: number;
}): string {
  const url = new URL(`${API_BASE}/api/export.csv`, window.location.origin);
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") url.searchParams.set(key, String(value));
  }
  return url.toString();
}

export async function downloadCsv(params: {
  date: string;
  countries: string;
  maturity_min: number;
  maturity_max: number;
}): Promise<void> {
  if (IS_STATIC_MODE) {
    await downloadStaticCsv(params);
    return;
  }
  const response = await fetch(exportUrl(params), { headers: authHeaders() });
  if (!response.ok) {
    throw new Error(`Export failed: ${response.status} ${response.statusText}`);
  }
  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const match = /filename="?([^";]+)"?/.exec(disposition);
  const filename = match?.[1] ?? "telebond-ladder.csv";
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}
