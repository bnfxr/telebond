import { useEffect, useMemo, useState } from "react";
import { api, downloadCsv } from "../lib/api";
import { curveOption } from "../lib/charts";
import { changeClass, fmtBps, fmtDate, fmtPct, fmtPrice, fmtTenor } from "../lib/format";
import type {
  Country,
  CurveResponse,
  LadderResponse,
  LadderRow,
  SearchResult,
} from "../types";
import { Chart } from "./Chart";
import { CountryChips } from "./CountryChips";
import { Segmented } from "./Segmented";
import { StatCard } from "./StatCard";

const MATURITY_PRESETS = [
  { value: "all", label: "All 6M–50Y", min: 6, max: 600 },
  { value: "short", label: "6M–2Y", min: 6, max: 24 },
  { value: "2-5", label: "2–5Y", min: 24, max: 60 },
  { value: "5-10", label: "5–10Y", min: 60, max: 120 },
  { value: "10-20", label: "10–20Y", min: 120, max: 240 },
  { value: "20+", label: "20–50Y", min: 240, max: 600 },
] as const;

type PresetValue = (typeof MATURITY_PRESETS)[number]["value"];
type SortKey = "country" | "tenor" | "ytm" | "spread" | "change12";

const SORT_KEYS: { key: SortKey; label: string }[] = [
  { key: "country", label: "Country" },
  { key: "tenor", label: "Maturity" },
  { key: "ytm", label: "Yield" },
  { key: "spread", label: "Spread" },
  { key: "change12", label: "Δ12M" },
];

function sortValue(row: LadderRow, key: SortKey): number | string {
  switch (key) {
    case "country":
      return row.country_code;
    case "tenor":
      return row.tenor_months;
    case "ytm":
      return row.ytm ?? Number.NEGATIVE_INFINITY;
    case "spread":
      return row.spread_vs_de_bps ?? Number.NEGATIVE_INFINITY;
    case "change12":
      return row.change_12m_bps ?? Number.NEGATIVE_INFINITY;
  }
}

export function Ladder({
  countries,
  onSelectBond,
}: {
  countries: Country[];
  onSelectBond: (isin: string) => void;
}) {
  const [selected, setSelected] = useState<string[]>(() => countries.map((c) => c.code));
  const [date, setDate] = useState("today");
  const [preset, setPreset] = useState<PresetValue>("all");
  const [view, setView] = useState<"chart" | "table">("chart");
  const [data, setData] = useState<LadderResponse | null>(null);
  const [curve, setCurve] = useState<CurveResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [sortKey, setSortKey] = useState<SortKey>("country");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");

  const maturity = MATURITY_PRESETS.find((item) => item.value === preset) ?? MATURITY_PRESETS[0];

  useEffect(() => {
    if (selected.length === 0) {
      setData({ as_of: null, count: 0, rows: [] });
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .ladder({
        date,
        countries: selected.join(","),
        maturity_min: maturity.min,
        maturity_max: maturity.max,
      })
      .then((response) => {
        if (!cancelled) setData(response);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [date, selected, maturity.min, maturity.max]);

  useEffect(() => {
    if (view !== "chart") return;
    if (selected.length === 0) {
      setCurve({ as_of: null, series: [] });
      return;
    }
    let cancelled = false;
    api
      .curve(selected.join(","), date)
      .then((response) => {
        if (!cancelled) setCurve(response);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [view, date, selected]);

  useEffect(() => {
    const term = query.trim();
    if (term.length < 2) {
      setResults([]);
      return;
    }
    const timer = window.setTimeout(() => {
      api
        .search(term)
        .then(setResults)
        .catch(() => setResults([]));
    }, 250);
    return () => window.clearTimeout(timer);
  }, [query]);

  const rows = useMemo(() => {
    const copy = [...(data?.rows ?? [])];
    copy.sort((a, b) => {
      const av = sortValue(a, sortKey);
      const bv = sortValue(b, sortKey);
      const direction = sortDir === "asc" ? 1 : -1;
      if (typeof av === "string" || typeof bv === "string") {
        return String(av).localeCompare(String(bv)) * direction;
      }
      return (av - bv) * direction;
    });
    return copy;
  }, [data, sortKey, sortDir]);

  const filteredCurveSeries = useMemo(() => {
    if (!curve) return [];
    return curve.series
      .map((item) => ({
        ...item,
        points: item.points.filter(
          (pt) => pt.tenor_months >= maturity.min && pt.tenor_months <= maturity.max,
        ),
      }))
      .filter((item) => item.points.length > 0);
  }, [curve, maturity.min, maturity.max]);

  const tenYear = rows.filter((row) => Math.abs(row.tenor_months - 120) <= 6);
  const avgTenYear =
    tenYear.length > 0
      ? tenYear.reduce((sum, row) => sum + (row.ytm ?? 0), 0) / tenYear.length
      : null;
  const widest = rows.reduce<LadderRow | null>((best, row) => {
    if (row.spread_vs_de_bps === null) return best;
    if (!best || (row.spread_vs_de_bps ?? 0) > (best.spread_vs_de_bps ?? 0)) return row;
    return best;
  }, null);

  function toggleCountry(code: string) {
    setSelected((current) =>
      current.includes(code) ? current.filter((item) => item !== code) : [...current, code],
    );
  }

  function toggleSort(key: SortKey) {
    if (key === sortKey) {
      setSortDir((current) => (current === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("asc");
    }
  }

  function selectResult(result: SearchResult) {
    setQuery("");
    setResults([]);
    onSelectBond(result.isin);
  }

  async function handleExport() {
    try {
      await downloadCsv({
        date,
        countries: selected.join(","),
        maturity_min: maturity.min,
        maturity_max: maturity.max,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed");
    }
  }

  return (
    <div className="stack">
      <section className="panel">
        <div className="toolbar">
          <div className="field grow search-field">
            <label htmlFor="bond-search">Search</label>
            <input
              id="bond-search"
              type="search"
              placeholder="Italy 3Y, Germany 10Y, ISIN…"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              autoComplete="off"
            />
            {results.length > 0 ? (
              <div className="search-results">
                {results.map((result) => (
                  <button
                    key={result.isin}
                    type="button"
                    className="search-result"
                    onClick={() => selectResult(result)}
                  >
                    <span>
                      <strong>{result.country_code}</strong> {result.name}
                    </span>
                    <span className="muted">{fmtTenor(result.tenor_months)}</span>
                  </button>
                ))}
              </div>
            ) : null}
          </div>

          <div className="field">
            <label htmlFor="date-select">Snapshot</label>
            <select id="date-select" value={date} onChange={(event) => setDate(event.target.value)}>
              <option value="today">Today</option>
              <option value="1m">1 month ago</option>
              <option value="3m">3 months ago</option>
              <option value="6m">6 months ago</option>
              <option value="12m">1 year ago</option>
              <option value="2y">2 years ago</option>
              <option value="5y">5 years ago</option>
              <option value="10y">10 years ago</option>
              <option value="20y">20 years ago</option>
              <option value="2001-01-31">Euro start (Jan 2001)</option>
            </select>
          </div>

          <div className="field">
            <label htmlFor="maturity-select">Maturity</label>
            <select
              id="maturity-select"
              value={preset}
              onChange={(event) => setPreset(event.target.value as PresetValue)}
            >
              {MATURITY_PRESETS.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label>View</label>
            <Segmented
              value={view}
              onChange={setView}
              options={[
                { value: "chart", label: "Curve" },
                { value: "table", label: "Table" },
              ]}
            />
          </div>

          <button type="button" className="btn" onClick={handleExport}>
            Export CSV
          </button>
        </div>

        <CountryChips
          countries={countries}
          selected={selected}
          onToggle={toggleCountry}
          onAll={() => setSelected(countries.map((c) => c.code))}
        />
      </section>

      <section className="stat-grid">
        <StatCard label="Snapshot" value={fmtDate(data?.as_of)} hint={`${data?.count ?? 0} bonds`} />
        <StatCard label="Avg 10Y yield" value={fmtPct(avgTenYear)} hint="Countries in view" />
        <StatCard
          label="Widest spread"
          value={widest ? fmtBps(widest.spread_vs_de_bps) : "—"}
          hint={widest ? `${widest.country_name} ${fmtTenor(widest.tenor_months)}` : "vs Bund"}
          tone="up"
        />
        <StatCard label="Data" value="Since 2001" hint="Official central banks" />
      </section>

      {error ? <div className="alert alert-error">{error}</div> : null}

      <section className="panel">
        {view === "chart" ? (
          <div className="chart-card">
            <div className="chart-head">
              <div>
                <h2>Yield curve</h2>
                <p className="muted">
                  {curve?.as_of ? `As of ${fmtDate(curve.as_of)}` : "Selected snapshot"}
                </p>
              </div>
            </div>
            {filteredCurveSeries.length > 0 ? (
              <Chart option={curveOption(filteredCurveSeries)} height={360} />
            ) : selected.length === 0 ? (
              <div className="empty">Select at least one country.</div>
            ) : (
              <div className="empty">Loading curve…</div>
            )}
          </div>
        ) : loading ? (
          <div className="empty">Loading ladder…</div>
        ) : rows.length === 0 ? (
          <div className="empty">No bonds match these filters.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  {SORT_KEYS.map((item) => (
                    <th
                      key={item.key}
                      className={item.key === "country" ? "" : "num"}
                      onClick={() => toggleSort(item.key)}
                      aria-sort={
                        sortKey === item.key
                          ? sortDir === "asc"
                            ? "ascending"
                            : "descending"
                          : "none"
                      }
                    >
                      {item.label}
                      {sortKey === item.key ? (sortDir === "asc" ? " ↑" : " ↓") : ""}
                    </th>
                  ))}
                  <th className="num">Δ1M</th>
                  <th className="num">Δ3M</th>
                  <th className="num">Δ6M</th>
                  <th className="num hide-sm">Coupon</th>
                  <th className="num hide-sm">Price</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr
                    key={row.isin}
                    onClick={() => onSelectBond(row.isin)}
                    title={`${row.name} · ${row.isin}`}
                  >
                    <td>
                      <span className="country-cell">
                        <span className="country-code">{row.country_code}</span>
                        <span className="hide-sm">{row.country_name}</span>
                      </span>
                    </td>
                    <td className="num">{fmtTenor(row.tenor_months)}</td>
                    <td className="num strong">{fmtPct(row.ytm)}</td>
                    <td className="num">
                      <span className={changeClass(row.spread_vs_de_bps)}>
                        {fmtBps(row.spread_vs_de_bps)}
                      </span>
                    </td>
                    <td className="num">
                      <span className={changeClass(row.change_12m_bps)}>
                        {fmtBps(row.change_12m_bps)}
                      </span>
                    </td>
                    <td className="num">
                      <span className={changeClass(row.change_1m_bps)}>
                        {fmtBps(row.change_1m_bps)}
                      </span>
                    </td>
                    <td className="num">
                      <span className={changeClass(row.change_3m_bps)}>
                        {fmtBps(row.change_3m_bps)}
                      </span>
                    </td>
                    <td className="num">
                      <span className={changeClass(row.change_6m_bps)}>
                        {fmtBps(row.change_6m_bps)}
                      </span>
                    </td>
                    <td className="num hide-sm">{fmtPct(row.coupon, 2)}</td>
                    <td className="num hide-sm">{fmtPrice(row.price)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
