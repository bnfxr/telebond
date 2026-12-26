import type {
  BondDetail,
  BondInfo,
  CompareResponse,
  CompareRow,
  CompareSeries,
  Country,
  CurveEvolutionResponse,
  CurveResponse,
  CurveSeries,
  CurveShiftRow,
  CurveSnapshot,
  LadderResponse,
  LadderRow,
  MetaResponse,
  PeriodStat,
  SearchResult,
  SpreadResponse,
  SpreadRow,
} from "../types";

interface CountryHistoryFile {
  country_code: string;
  country_name: string;
  dates: string[];
  tenors: Record<string, [number[], number[]]>;
}

const PERIODS: Record<string, number> = {
  "1m": 1,
  "3m": 3,
  "6m": 6,
  "12m": 12,
};

const SNAPSHOT_PERIODS: Record<string, number> = {
  "1m": 1,
  "3m": 3,
  "6m": 6,
  "12m": 12,
  "1y": 12,
  "2y": 24,
  "5y": 60,
  "10y": 120,
  "20y": 240,
};

const RANGE_MONTHS: Record<string, number | null> = {
  "1m": 1,
  "3m": 3,
  "6m": 6,
  "1y": 12,
  "2y": 24,
  "5y": 60,
  "10y": 120,
  "20y": 240,
  all: null,
};

const PERIOD_LABELS: Record<string, string> = {
  today: "Today",
  "1m": "1M ago",
  "3m": "3M ago",
  "6m": "6M ago",
  "12m": "1Y ago",
  "1y": "1Y ago",
  "2y": "2Y ago",
  "5y": "5Y ago",
  "10y": "10Y ago",
  "20y": "20Y ago",
};

const COUNTRY_ALIASES: Record<string, string> = {
  italy: "IT",
  italia: "IT",
  germany: "DE",
  deutschland: "DE",
  germania: "DE",
  france: "FR",
  francia: "FR",
  spain: "ES",
  spagna: "ES",
  greece: "GR",
  grecia: "GR",
  belgium: "BE",
  belgio: "BE",
  austria: "AT",
  netherlands: "NL",
  holland: "NL",
  "paesi bassi": "NL",
  olanda: "NL",
};

const ALL_CODES = ["IT", "DE", "FR", "ES", "GR", "BE", "AT", "NL"];

function dataBase(): string {
  const base = import.meta.env.BASE_URL ?? "/";
  return `${base.endsWith("/") ? base : `${base}/`}data`;
}

async function fetchJson<T>(relativePath: string): Promise<T> {
  const response = await fetch(`${dataBase()}/${relativePath}`);
  if (!response.ok) {
    throw new Error(`Static data error (${response.status}): ${relativePath}`);
  }
  return (await response.json()) as T;
}

let metaCache: Promise<MetaResponse> | null = null;
let countriesCache: Promise<Country[]> | null = null;
let bondsCache: Promise<BondInfo[]> | null = null;
const historyCache = new Map<string, Promise<CountryHistoryFile>>();

function loadMeta(): Promise<MetaResponse> {
  if (!metaCache) metaCache = fetchJson<MetaResponse>("meta.json");
  return metaCache;
}

function loadCountries(): Promise<Country[]> {
  if (!countriesCache) countriesCache = fetchJson<Country[]>("countries.json");
  return countriesCache;
}

function loadBonds(): Promise<BondInfo[]> {
  if (!bondsCache) bondsCache = fetchJson<BondInfo[]>("bonds.json");
  return bondsCache;
}

function loadHistory(code: string): Promise<CountryHistoryFile> {
  const upper = code.toUpperCase();
  let promise = historyCache.get(upper);
  if (!promise) {
    promise = fetchJson<CountryHistoryFile>(`history/${upper}.json`);
    historyCache.set(upper, promise);
  }
  return promise;
}

function parseIso(iso: string): [number, number, number] {
  const [y, m, d] = iso.split("-").map(Number);
  return [y, m, d];
}

function daysInMonth(year: number, month1To12: number): number {
  return new Date(Date.UTC(year, month1To12, 0)).getUTCDate();
}

function shiftMonths(iso: string, months: number): string {
  const [y, m, d] = parseIso(iso);
  const total = y * 12 + (m - 1) - months;
  const newY = Math.floor(total / 12);
  const newM = ((total % 12) + 12) % 12 + 1;
  const clampedD = Math.min(d, daysInMonth(newY, newM));
  return `${String(newY).padStart(4, "0")}-${String(newM).padStart(2, "0")}-${String(clampedD).padStart(2, "0")}`;
}

function subDays(iso: string, days: number): string {
  const [y, m, d] = parseIso(iso);
  const ms = Date.UTC(y, m - 1, d) - days * 86_400_000;
  return new Date(ms).toISOString().slice(0, 10);
}

function isIsoDate(expr: string): boolean {
  return /^\d{4}-\d{2}-\d{2}$/.test(expr);
}

function roundTo(val: number, digits: number): number {
  const factor = 10 ** digits;
  return Math.round(val * factor) / factor;
}

function bondPrice(ytm: number, coupon: number, years: number, freq = 1): number {
  if (years <= 0) return 100.0;
  const periods = Math.max(1, Math.round(years * freq));
  const couponPayment = coupon / freq;
  const periodYield = ytm / 100.0 / freq;
  if (periodYield <= -0.999) return 0.0;
  const discount = 1.0 + periodYield;
  let pvCoupons = 0.0;
  for (let k = 1; k <= periods; k += 1) {
    pvCoupons += couponPayment / discount ** k;
  }
  const pvPar = 100.0 / discount ** periods;
  return pvCoupons + pvPar;
}

function yieldChangeBps(current: number | null, previous: number | null): number | null {
  if (current === null || previous === null) return null;
  return roundTo((current - previous) * 100.0, 2);
}

function priceChangePct(current: number | null, previous: number | null): number | null {
  if (current === null || previous === null || previous === 0) return null;
  return roundTo((current / previous - 1.0) * 100.0, 3);
}

function spreadBps(countryYield: number | null, baseYield: number | null): number | null {
  if (countryYield === null || baseYield === null) return null;
  return roundTo((countryYield - baseYield) * 100.0, 2);
}

function interpolateYield(points: [number, number][], tenor: number): number | null {
  if (points.length === 0) return null;
  const ordered = [...points].sort((a, b) => a[0] - b[0]);
  if (tenor <= ordered[0][0]) return ordered[0][1];
  if (tenor >= ordered[ordered.length - 1][0]) return ordered[ordered.length - 1][1];
  for (let i = 0; i < ordered.length - 1; i += 1) {
    const [x0, y0] = ordered[i];
    const [x1, y1] = ordered[i + 1];
    if (x0 <= tenor && tenor <= x1) {
      if (Math.abs(x1 - x0) < 1e-9) return y1;
      const w = (tenor - x0) / (x1 - x0);
      return y0 + w * (y1 - y0);
    }
  }
  return ordered[ordered.length - 1][1];
}

function latestPosAtOrBefore(dates: string[], indices: number[], target: string): number {
  let lo = 0;
  let hi = indices.length - 1;
  let ans = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (dates[indices[mid]] <= target) {
      ans = mid;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  return ans;
}

function latestDateAtOrBefore(dates: string[], target: string): string | null {
  let lo = 0;
  let hi = dates.length - 1;
  let ans = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (dates[mid] <= target) {
      ans = mid;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  return ans >= 0 ? dates[ans] : null;
}

function curvePointsAt(
  hist: CountryHistoryFile,
  target: string,
  maxAgeDays = 90,
): [number, number][] {
  const minDate = subDays(target, maxAgeDays);
  const points: [number, number][] = [];
  for (const [tenorStr, [indices, values]] of Object.entries(hist.tenors)) {
    const pos = latestPosAtOrBefore(hist.dates, indices, target);
    if (pos >= 0 && hist.dates[indices[pos]] >= minDate) {
      points.push([Number(tenorStr), values[pos]]);
    }
  }
  points.sort((a, b) => a[0] - b[0]);
  return points;
}

function quoteAtTenor(
  hist: CountryHistoryFile,
  tenorMonths: number,
  target: string,
): { date: string; ytm: number } | null {
  const entry = hist.tenors[String(tenorMonths)];
  if (!entry) return null;
  const [indices, values] = entry;
  const pos = latestPosAtOrBefore(hist.dates, indices, target);
  if (pos < 0) return null;
  return { date: hist.dates[indices[pos]], ytm: values[pos] };
}

function parseCodes(raw: string | undefined, fallback: string[]): string[] {
  if (!raw) return fallback;
  const list = raw
    .split(",")
    .map((s) => s.trim().toUpperCase())
    .filter(Boolean);
  return list.length > 0 ? list : fallback;
}

function resolveDateFromLatest(
  latest: string | null,
  expr: string,
  allHistories: CountryHistoryFile[],
): string | null {
  if (!latest) return null;
  const cleaned = (expr || "today").trim().toLowerCase();
  let target = latest;
  if (cleaned === "today" || cleaned === "latest" || cleaned === "") {
    return latest;
  } else if (cleaned in SNAPSHOT_PERIODS) {
    target = shiftMonths(latest, SNAPSHOT_PERIODS[cleaned]);
  } else if (isIsoDate(cleaned)) {
    target = cleaned;
  } else {
    return latest;
  }

  let best: string | null = null;
  for (const hist of allHistories) {
    const candidate = latestDateAtOrBefore(hist.dates, target);
    if (candidate && (!best || candidate > best)) {
      best = candidate;
    }
  }
  return best;
}

function curveHistoryForTenor(
  hist: CountryHistoryFile,
  tenorMonths: number,
  start: string,
  end: string,
): { date: string; ytm: number }[] {
  const direct = hist.tenors[String(tenorMonths)];
  if (direct) {
    const [indices, values] = direct;
    const result: { date: string; ytm: number }[] = [];
    for (let i = 0; i < indices.length; i += 1) {
      const d = hist.dates[indices[i]];
      if (d < start) continue;
      if (d > end) break;
      result.push({ date: d, ytm: roundTo(values[i], 6) });
    }
    return result;
  }

  // Bracketed interpolation fallback (e.g., IT 2Y between 1Y BOT and 3Y BTP)
  const tenors = Object.keys(hist.tenors).map(Number);
  if (tenors.length < 2) return [];
  const minT = Math.min(...tenors);
  const maxT = Math.max(...tenors);
  if (minT >= tenorMonths || maxT <= tenorMonths) return [];

  // Map date index -> list of (tenor, ytm) updates
  const updatesByIdx = new Map<number, [number, number][]>();
  for (const [tenorStr, [indices, values]] of Object.entries(hist.tenors)) {
    const t = Number(tenorStr);
    for (let i = 0; i < indices.length; i += 1) {
      const dateIdx = indices[i];
      if (hist.dates[dateIdx] > end) break;
      let bucket = updatesByIdx.get(dateIdx);
      if (!bucket) {
        bucket = [];
        updatesByIdx.set(dateIdx, bucket);
      }
      bucket.push([t, values[i]]);
    }
  }

  const sortedDateIdxs = Array.from(updatesByIdx.keys()).sort((a, b) => a - b);
  const latestByTenor = new Map<number, number>();
  const interpolated: { date: string; ytm: number }[] = [];

  for (const dateIdx of sortedDateIdxs) {
    const d = hist.dates[dateIdx];
    for (const [t, y] of updatesByIdx.get(dateIdx) ?? []) {
      latestByTenor.set(t, y);
    }
    if (d < start) continue;
    const obsTenors = Array.from(latestByTenor.keys());
    if (
      obsTenors.length >= 2 &&
      Math.min(...obsTenors) < tenorMonths &&
      Math.max(...obsTenors) > tenorMonths
    ) {
      const val = interpolateYield(Array.from(latestByTenor.entries()), tenorMonths);
      if (val !== null) {
        interpolated.push({ date: d, ytm: roundTo(val, 6) });
      }
    }
  }
  return interpolated;
}

function detectCountry(query: string): string | null {
  const lowered = query.toLowerCase();
  for (const [alias, code] of Object.entries(COUNTRY_ALIASES)) {
    if (lowered.includes(alias)) return code;
  }
  for (const code of ALL_CODES) {
    const re = new RegExp(`\\b${code.toLowerCase()}\\b`);
    if (re.test(lowered)) return code;
  }
  return null;
}

function detectTenorMonths(query: string): number | null {
  const match =
    /(?:^|[^\w])(\d+(?:\.\d+)?)\s*(y|yr|yrs|year|years|anni|anno|m|mo|month|months|mesi|mese)\b/i.exec(
      query,
    );
  if (!match) return null;
  const val = Number(match[1]);
  const unit = match[2].toLowerCase();
  if (unit.startsWith("y") || unit === "anni" || unit === "anno") {
    return Math.round(val * 12);
  }
  return Math.round(val);
}

export const staticApi = {
  countries: (): Promise<Country[]> => loadCountries(),
  meta: (): Promise<MetaResponse> => loadMeta(),

  ladder: async (params: {
    date: string;
    countries: string;
    maturity_min: number;
    maturity_max: number;
  }): Promise<LadderResponse> => {
    const [meta, bonds, countries] = await Promise.all([
      loadMeta(),
      loadBonds(),
      loadCountries(),
    ]);
    const codes = parseCodes(
      params.countries,
      countries.map((c) => c.code),
    );
    const neededCodes = Array.from(new Set([...codes, "DE"]));
    const histories = await Promise.all(neededCodes.map(loadHistory));
    const histMap = new Map(histories.map((h) => [h.country_code, h]));

    const asOf = resolveDateFromLatest(meta.last_quote_date, params.date, histories);
    if (!asOf) return { as_of: null, count: 0, rows: [] };

    const deHist = histMap.get("DE");
    const deCurve = deHist ? curvePointsAt(deHist, asOf) : [];
    const codeSet = new Set(codes);
    const rows: LadderRow[] = [];

    for (const bond of bonds) {
      if (!codeSet.has(bond.country_code)) continue;
      if (bond.tenor_months < params.maturity_min || bond.tenor_months > params.maturity_max) {
        continue;
      }
      const hist = histMap.get(bond.country_code);
      if (!hist) continue;
      const quote = quoteAtTenor(hist, bond.tenor_months, asOf);
      if (!quote) continue;

      const residualYears = bond.tenor_months / 12.0;
      const price = roundTo(bondPrice(quote.ytm, bond.coupon, residualYears), 4);
      const changes: Record<string, number | null> = {};
      const priceChanges: Record<string, number | null> = {};
      for (const [key, months] of Object.entries(PERIODS)) {
        const prev = quoteAtTenor(hist, bond.tenor_months, shiftMonths(asOf, months));
        const prevPrice = prev
          ? roundTo(bondPrice(prev.ytm, bond.coupon, residualYears), 4)
          : null;
        changes[key] = yieldChangeBps(quote.ytm, prev?.ytm ?? null);
        priceChanges[key] = priceChangePct(price, prevPrice);
      }

      const deYield = interpolateYield(deCurve, bond.tenor_months);
      rows.push({
        isin: bond.isin,
        name: bond.name,
        country_code: bond.country_code,
        country_name: bond.country_name,
        coupon: bond.coupon,
        maturity_date: bond.maturity_date,
        tenor_months: bond.tenor_months,
        price,
        ytm: roundTo(quote.ytm, 6),
        spread_vs_de_bps: spreadBps(quote.ytm, deYield),
        change_1m_bps: changes["1m"],
        change_3m_bps: changes["3m"],
        change_6m_bps: changes["6m"],
        change_12m_bps: changes["12m"],
        price_change_1m_pct: priceChanges["1m"],
        price_change_3m_pct: priceChanges["3m"],
        price_change_6m_pct: priceChanges["6m"],
        price_change_12m_pct: priceChanges["12m"],
        as_of: quote.date,
      });
    }

    rows.sort((a, b) =>
      a.country_code !== b.country_code
        ? a.country_code.localeCompare(b.country_code)
        : a.tenor_months - b.tenor_months,
    );
    return { as_of: asOf, count: rows.length, rows };
  },

  bond: async (isin: string, range: string): Promise<BondDetail> => {
    const bonds = await loadBonds();
    const bond = bonds.find((b) => b.isin === isin);
    if (!bond) throw new Error("404 Bond not found");

    const [hist, deHist] = await Promise.all([
      loadHistory(bond.country_code),
      loadHistory("DE"),
    ]);
    const entry = hist.tenors[String(bond.tenor_months)];
    if (!entry || entry[0].length === 0) throw new Error("404 Bond not found");

    const [indices, values] = entry;
    const asOf = hist.dates[indices[indices.length - 1]];
    const currentYtm = values[values.length - 1];
    const residualYears = bond.tenor_months / 12.0;
    const currentPrice = roundTo(bondPrice(currentYtm, bond.coupon, residualYears), 4);
    const deYield = interpolateYield(curvePointsAt(deHist, asOf), bond.tenor_months);

    const stats: PeriodStat[] = [
      {
        period: "today",
        date: asOf,
        price: currentPrice,
        ytm: roundTo(currentYtm, 6),
        yield_change_bps: 0.0,
        price_change_pct: 0.0,
      },
    ];
    for (const [key, months] of Object.entries(PERIODS)) {
      const prev = quoteAtTenor(hist, bond.tenor_months, shiftMonths(asOf, months));
      const prevPrice = prev
        ? roundTo(bondPrice(prev.ytm, bond.coupon, residualYears), 4)
        : null;
      stats.push({
        period: key,
        date: prev?.date ?? null,
        price: prevPrice,
        ytm: prev ? roundTo(prev.ytm, 6) : null,
        yield_change_bps: yieldChangeBps(currentYtm, prev?.ytm ?? null),
        price_change_pct: priceChangePct(currentPrice, prevPrice),
      });
    }

    const rangeMonths = range in RANGE_MONTHS ? RANGE_MONTHS[range] : 12;
    const minDate = rangeMonths !== null ? shiftMonths(asOf, rangeMonths) : "1900-01-01";
    const history: { date: string; price: number; ytm: number }[] = [];
    for (let i = 0; i < indices.length; i += 1) {
      const d = hist.dates[indices[i]];
      if (d < minDate) continue;
      const ytm = roundTo(values[i], 6);
      history.push({
        date: d,
        price: roundTo(bondPrice(ytm, bond.coupon, residualYears), 4),
        ytm,
      });
    }

    return {
      bond,
      as_of: asOf,
      current_price: currentPrice,
      current_ytm: roundTo(currentYtm, 6),
      spread_vs_de_bps: spreadBps(currentYtm, deYield),
      stats,
      history,
    };
  },

  curve: async (countriesRaw: string, dateExpr = "today"): Promise<CurveResponse> => {
    const [meta, countries] = await Promise.all([loadMeta(), loadCountries()]);
    const codes = parseCodes(
      countriesRaw,
      countries.map((c) => c.code),
    ).sort();
    const histories = await Promise.all(codes.map(loadHistory));
    const asOf = resolveDateFromLatest(meta.last_curve_date, dateExpr, histories);
    if (!asOf) return { as_of: null, series: [] };

    const series: CurveSeries[] = [];
    for (const hist of histories) {
      const points = curvePointsAt(hist, asOf);
      if (points.length === 0) continue;
      series.push({
        country_code: hist.country_code,
        country_name: hist.country_name,
        points: points.map(([tenor_months, ytm]) => ({
          tenor_months,
          ytm: roundTo(ytm, 6),
        })),
      });
    }
    return { as_of: asOf, series };
  },

  curveEvolution: async (
    country: string,
    periodsRaw: string,
  ): Promise<CurveEvolutionResponse> => {
    const code = country.trim().toUpperCase();
    const countries = await loadCountries();
    const countryInfo = countries.find((c) => c.code === code);
    if (!countryInfo) throw new Error("404 Country not found");

    const hist = await loadHistory(code);
    const countryLatest = hist.dates.length > 0 ? hist.dates[hist.dates.length - 1] : null;
    if (!countryLatest) {
      return {
        country_code: code,
        country_name: countryInfo.name,
        as_of: null,
        snapshots: [],
        rows: [],
      };
    }

    const rawPeriods = (periodsRaw || "today,1m,3m,6m,1y,5y")
      .split(",")
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);
    const ordered: string[] = ["today"];
    for (const item of rawPeriods) {
      if (item !== "today" && !ordered.includes(item)) ordered.push(item);
    }

    const snapshots: CurveSnapshot[] = [];
    const snapshotMaps = new Map<string, Map<number, number>>();
    const allTenors = new Set<number>();

    for (const period of ordered) {
      let target: string;
      if (period === "today") {
        target = countryLatest;
      } else if (period in SNAPSHOT_PERIODS) {
        target = shiftMonths(countryLatest, SNAPSHOT_PERIODS[period]);
      } else if (isIsoDate(period)) {
        target = period;
      } else {
        continue;
      }

      const candidate = latestDateAtOrBefore(hist.dates, target);
      const minDate = subDays(target, 90);
      const resolvedDate = candidate && candidate >= minDate ? candidate : null;
      const pts = resolvedDate
        ? curvePointsAt(hist, resolvedDate).filter(([t]) => t >= 6 && t <= 600)
        : [];
      const ptMap = new Map<number, number>(pts.map(([t, y]) => [t, roundTo(y, 6)]));
      snapshotMaps.set(period, ptMap);
      for (const t of ptMap.keys()) allTenors.add(t);

      snapshots.push({
        period,
        label: PERIOD_LABELS[period] ?? period,
        as_of: resolvedDate,
        points: pts.map(([tenor_months, ytm]) => ({
          tenor_months,
          ytm: roundTo(ytm, 6),
        })),
      });
    }

    const currentMap = snapshotMaps.get("today") ?? new Map<number, number>();
    const comparePeriods = snapshots.filter((s) => s.period !== "today").map((s) => s.period);
    const rows: CurveShiftRow[] = Array.from(allTenors)
      .sort((a, b) => a - b)
      .map((tenor) => {
        const currentYtm = currentMap.get(tenor) ?? null;
        const values: Record<string, number | null> = {};
        const changes_bps: Record<string, number | null> = {};
        for (const period of comparePeriods) {
          const past = snapshotMaps.get(period)?.get(tenor) ?? null;
          values[period] = past;
          changes_bps[period] = yieldChangeBps(currentYtm, past);
        }
        return {
          tenor_months: tenor,
          current_ytm: currentYtm,
          values,
          changes_bps,
        };
      });

    return {
      country_code: code,
      country_name: countryInfo.name,
      as_of: countryLatest,
      snapshots,
      rows,
    };
  },

  compare: async (
    countriesRaw: string,
    tenor: number,
    range: string,
    base = "DE",
  ): Promise<CompareResponse> => {
    const [meta, countries] = await Promise.all([loadMeta(), loadCountries()]);
    const asOf = meta.last_curve_date;
    const baseCode = base.toUpperCase();
    if (!asOf) {
      return { base: baseCode, tenor_months: tenor, as_of: null, series: [], rows: [] };
    }

    const codes = parseCodes(
      countriesRaw,
      countries.map((c) => c.code),
    );
    if (!codes.includes(baseCode)) codes.push(baseCode);

    const histories = await Promise.all(codes.map(loadHistory));
    const histMap = new Map(histories.map((h) => [h.country_code, h]));

    const rangeMonths = range in RANGE_MONTHS ? RANGE_MONTHS[range] : 12;
    const start = rangeMonths !== null ? shiftMonths(asOf, rangeMonths) : "1990-01-01";

    const baseHist = histMap.get(baseCode);
    const baseYield = baseHist ? interpolateYield(curvePointsAt(baseHist, asOf), tenor) : null;

    const series: CompareSeries[] = [];
    const rows: CompareRow[] = [];

    for (const code of codes) {
      const hist = histMap.get(code);
      if (!hist) continue;
      const points = curveHistoryForTenor(hist, tenor, start, asOf);
      if (points.length === 0) continue;

      series.push({
        country_code: code,
        country_name: hist.country_name,
        points,
      });

      const current = points[points.length - 1];
      const changes: Record<string, number | null> = {};
      for (const [key, periodMonths] of Object.entries(PERIODS)) {
        const target = shiftMonths(asOf, periodMonths);
        const prevYtm = interpolateYield(curvePointsAt(hist, target), tenor);
        changes[key] = yieldChangeBps(current.ytm, prevYtm);
      }

      rows.push({
        country_code: code,
        country_name: hist.country_name,
        ytm: roundTo(current.ytm, 6),
        spread_vs_base_bps: spreadBps(current.ytm, baseYield),
        change_1m_bps: changes["1m"],
        change_3m_bps: changes["3m"],
        change_6m_bps: changes["6m"],
        change_12m_bps: changes["12m"],
      });
    }

    rows.sort((a, b) => a.country_code.localeCompare(b.country_code));
    return {
      base: baseCode,
      tenor_months: tenor,
      as_of: asOf,
      series,
      rows,
    };
  },

  spreads: async (
    base: string,
    tenor: number,
    dateExpr = "today",
  ): Promise<SpreadResponse> => {
    const [meta, countries] = await Promise.all([loadMeta(), loadCountries()]);
    const baseCode = base.toUpperCase();
    const histories = await Promise.all(countries.map((c) => loadHistory(c.code)));
    const asOf = resolveDateFromLatest(meta.last_curve_date, dateExpr, histories);
    if (!asOf) return { base: baseCode, tenor_months: tenor, as_of: null, rows: [] };

    const histMap = new Map(histories.map((h) => [h.country_code, h]));
    const baseHist = histMap.get(baseCode);
    const baseYield = baseHist ? interpolateYield(curvePointsAt(baseHist, asOf), tenor) : null;

    const rows: SpreadRow[] = [];
    for (const country of countries) {
      const hist = histMap.get(country.code);
      if (!hist) continue;
      const ytm = interpolateYield(curvePointsAt(hist, asOf), tenor);
      if (ytm === null) continue;
      rows.push({
        country_code: country.code,
        country_name: country.name,
        ytm: roundTo(ytm, 6),
        spread_vs_base_bps: spreadBps(ytm, baseYield),
      });
    }

    rows.sort((a, b) => {
      if (a.spread_vs_base_bps === null && b.spread_vs_base_bps === null) return 0;
      if (a.spread_vs_base_bps === null) return 1;
      if (b.spread_vs_base_bps === null) return -1;
      return a.spread_vs_base_bps - b.spread_vs_base_bps;
    });
    return { base: baseCode, tenor_months: tenor, as_of: asOf, rows };
  },

  search: async (q: string, limit = 25): Promise<SearchResult[]> => {
    const term = q.trim();
    if (!term) return [];
    const lowered = term.toLowerCase();
    const bonds = await loadBonds();

    const toResult = (b: BondInfo): SearchResult => ({
      isin: b.isin,
      name: b.name,
      country_code: b.country_code,
      country_name: b.country_name,
      maturity_date: b.maturity_date,
      tenor_months: b.tenor_months,
    });

    const isinMatches = bonds.filter((b) => b.isin.toLowerCase().includes(lowered)).map(toResult);
    if (isinMatches.length > 0) {
      isinMatches.sort((a, b) => {
        const aExact = a.isin.toLowerCase() === lowered ? 0 : 1;
        const bExact = b.isin.toLowerCase() === lowered ? 0 : 1;
        if (aExact !== bExact) return aExact - bExact;
        const aPre = a.isin.toLowerCase().startsWith(lowered) ? 0 : 1;
        const bPre = b.isin.toLowerCase().startsWith(lowered) ? 0 : 1;
        if (aPre !== bPre) return aPre - bPre;
        return a.country_code !== b.country_code
          ? a.country_code.localeCompare(b.country_code)
          : a.tenor_months - b.tenor_months;
      });
      return isinMatches.slice(0, limit);
    }

    const countryCode = detectCountry(term);
    const tenor = detectTenorMonths(term);
    if (countryCode !== null || tenor !== null) {
      const results = bonds
        .filter((b) => countryCode === null || b.country_code === countryCode)
        .map(toResult);
      if (tenor !== null) {
        results.sort((a, b) => {
          const aName = a.name.toLowerCase().includes(lowered) ? 0 : 1;
          const bName = b.name.toLowerCase().includes(lowered) ? 0 : 1;
          if (aName !== bName) return aName - bName;
          const diff = Math.abs(a.tenor_months - tenor) - Math.abs(b.tenor_months - tenor);
          return diff !== 0 ? diff : a.country_code.localeCompare(b.country_code);
        });
      } else {
        results.sort((a, b) =>
          a.country_code !== b.country_code
            ? a.country_code.localeCompare(b.country_code)
            : a.tenor_months - b.tenor_months,
        );
      }
      return results.slice(0, limit);
    }

    const tokens = lowered.split(/\s+/).filter(Boolean);
    const textMatches = bonds
      .filter((b) => {
        const hay = `${b.isin} ${b.name} ${b.country_name}`.toLowerCase();
        return tokens.every((tok) => hay.includes(tok));
      })
      .map(toResult);
    textMatches.sort((a, b) =>
      a.country_code !== b.country_code
        ? a.country_code.localeCompare(b.country_code)
        : a.tenor_months - b.tenor_months,
    );
    return textMatches.slice(0, limit);
  },
};

function csvEscape(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return "";
  const str = String(value);
  if (str.includes(",") || str.includes('"') || str.includes("\n")) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

export async function downloadStaticCsv(params: {
  date: string;
  countries: string;
  maturity_min: number;
  maturity_max: number;
}): Promise<void> {
  const data = await staticApi.ladder(params);
  const header = [
    "country_code",
    "country_name",
    "isin",
    "name",
    "maturity_date",
    "tenor_months",
    "coupon",
    "price",
    "ytm",
    "spread_vs_de_bps",
    "change_1m_bps",
    "change_3m_bps",
    "change_6m_bps",
    "change_12m_bps",
    "price_change_1m_pct",
    "price_change_3m_pct",
    "price_change_6m_pct",
    "price_change_12m_pct",
    "as_of",
  ];
  const lines = [header.join(",")];
  for (const row of data.rows) {
    lines.push(
      [
        row.country_code,
        row.country_name,
        row.isin,
        row.name,
        row.maturity_date,
        row.tenor_months,
        row.coupon,
        row.price,
        row.ytm,
        row.spread_vs_de_bps,
        row.change_1m_bps,
        row.change_3m_bps,
        row.change_6m_bps,
        row.change_12m_bps,
        row.price_change_1m_pct,
        row.price_change_3m_pct,
        row.price_change_6m_pct,
        row.price_change_12m_pct,
        row.as_of,
      ]
        .map(csvEscape)
        .join(","),
    );
  }
  const blob = new Blob([`${lines.join("\n")}\n`], { type: "text/csv;charset=utf-8" });
  const filename = `telebond-ladder-${data.as_of ?? "empty"}.csv`;
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}
