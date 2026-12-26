import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { curveEvolutionOption, historyOption, spreadOption } from "../lib/charts";
import { countryColor } from "../lib/countries";
import {
  changeClass,
  fmtBps,
  fmtCurveTenor,
  fmtDate,
  fmtPct,
  fmtTenor,
} from "../lib/format";
import type {
  CompareResponse,
  Country,
  CurveEvolutionResponse,
  SpreadResponse,
} from "../types";
import { Chart } from "./Chart";
import { CountryChips } from "./CountryChips";
import { Segmented } from "./Segmented";

const TENORS = [6, 12, 24, 36, 60, 84, 120, 180, 240, 300, 360, 600];
const RANGES = [
  { value: "1m", label: "1M" },
  { value: "3m", label: "3M" },
  { value: "6m", label: "6M" },
  { value: "1y", label: "1Y" },
  { value: "5y", label: "5Y" },
  { value: "10y", label: "10Y" },
  { value: "all", label: "All" },
] as const;

const SHIFT_PERIODS = [
  { value: "1m", label: "1M ago" },
  { value: "3m", label: "3M ago" },
  { value: "6m", label: "6M ago" },
  { value: "1y", label: "1Y ago" },
  { value: "2y", label: "2Y ago" },
  { value: "5y", label: "5Y ago" },
  { value: "10y", label: "10Y ago" },
  { value: "20y", label: "20Y ago" },
  { value: "2001-01-31", label: "Jan 2001" },
] as const;

type RangeValue = (typeof RANGES)[number]["value"];
type ViewValue = "curve" | "history" | "spread";

export function Compare({ countries }: { countries: Country[] }) {
  const [view, setView] = useState<ViewValue>("curve");

  // Curve evolution (single state across time)
  const [curveCountry, setCurveCountry] = useState<string>("IT");
  const [shiftPeriods, setShiftPeriods] = useState<string[]>([
    "1m",
    "6m",
    "1y",
    "5y",
  ]);
  const [customDate, setCustomDate] = useState<string>("");
  const [evolution, setEvolution] = useState<CurveEvolutionResponse | null>(null);

  // History & Spread (multi-country)
  const [selected, setSelected] = useState<string[]>(["IT", "DE", "FR", "ES"]);
  const [tenor, setTenor] = useState(120);
  const [range, setRange] = useState<RangeValue>("5y");
  const [compare, setCompare] = useState<CompareResponse | null>(null);
  const [spreads, setSpreads] = useState<SpreadResponse | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const periodsParam = [
    "today",
    ...shiftPeriods,
    ...(customDate ? [customDate] : []),
  ].join(",");

  useEffect(() => {
    if (view !== "curve") return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .curveEvolution(curveCountry, periodsParam)
      .then((response) => {
        if (!cancelled) setEvolution(response);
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
  }, [view, curveCountry, periodsParam]);

  useEffect(() => {
    if (view === "curve") return;
    if (selected.length === 0) {
      setCompare(null);
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .compare(selected.join(","), tenor, range)
      .then((response) => {
        if (!cancelled) setCompare(response);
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
  }, [view, selected, tenor, range]);

  useEffect(() => {
    if (view !== "spread" || selected.length === 0) return;
    let cancelled = false;
    api
      .spreads("DE", tenor)
      .then((response) => {
        if (!cancelled) setSpreads(response);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [view, selected, tenor]);

  function toggleCountry(code: string) {
    setSelected((current) =>
      current.includes(code)
        ? current.filter((item) => item !== code)
        : [...current, code],
    );
  }

  function togglePeriod(value: string) {
    setShiftPeriods((current) => {
      if (current.includes(value)) {
        return current.filter((item) => item !== value);
      }
      const order = SHIFT_PERIODS.map((p) => p.value) as readonly string[];
      return [...current, value].sort(
        (a, b) => order.indexOf(a) - order.indexOf(b),
      );
    });
  }

  const filteredSpreadRows =
    spreads && selected.length > 0
      ? spreads.rows.filter((row) => selected.includes(row.country_code))
      : [];

  const historicalSnapshots =
    evolution?.snapshots.filter((snap) => snap.period !== "today") ?? [];

  const chart =
    view === "curve"
      ? evolution && evolution.snapshots.some((s) => s.points.length > 0)
        ? curveEvolutionOption(evolution.snapshots)
        : null
      : selected.length === 0
        ? null
        : view === "history" && compare
          ? historyOption(compare.series)
          : view === "spread" && filteredSpreadRows.length > 0
            ? spreadOption(filteredSpreadRows)
            : null;

  return (
    <div className="stack">
      <section className="panel">
        <div className="toolbar">
          <div className="field">
            <label>View</label>
            <Segmented
              value={view}
              onChange={setView}
              options={[
                { value: "curve", label: "Curve" },
                { value: "history", label: "History" },
                { value: "spread", label: "Spread" },
              ]}
            />
          </div>

          {view === "curve" ? (
            <div className="field">
              <label htmlFor="custom-compare-date">Compare date (2001+)</label>
              <div className="toolbar compact">
                <input
                  id="custom-compare-date"
                  type="date"
                  min="2001-01-01"
                  max={evolution?.as_of ?? undefined}
                  value={customDate}
                  onChange={(event) => setCustomDate(event.target.value)}
                />
                {customDate ? (
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => setCustomDate("")}
                  >
                    Clear
                  </button>
                ) : null}
              </div>
            </div>
          ) : (
            <>
              <div className="field">
                <label htmlFor="compare-tenor">Tenor</label>
                <select
                  id="compare-tenor"
                  value={tenor}
                  onChange={(event) => setTenor(Number(event.target.value))}
                >
                  {TENORS.map((months) => (
                    <option key={months} value={months}>
                      {fmtTenor(months)}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Range</label>
                <Segmented value={range} onChange={setRange} options={[...RANGES]} />
              </div>
            </>
          )}
        </div>

        {view === "curve" ? (
          <>
            <div className="chips" aria-label="State">
              {countries.map((country) => {
                const active = curveCountry === country.code;
                return (
                  <button
                    key={country.code}
                    type="button"
                    className={`chip ${active ? "chip-active" : ""}`}
                    aria-pressed={active}
                    onClick={() => setCurveCountry(country.code)}
                  >
                    <span
                      className="chip-dot"
                      style={{ backgroundColor: countryColor(country.code) }}
                    />
                    {country.name}
                  </button>
                );
              })}
            </div>
            <div className="chips" aria-label="Comparison periods">
              <span className="chip chip-active" aria-current="true">
                Today
              </span>
              {SHIFT_PERIODS.map((item) => {
                const active = shiftPeriods.includes(item.value);
                return (
                  <button
                    key={item.value}
                    type="button"
                    className={`chip ${active ? "chip-active" : ""}`}
                    aria-pressed={active}
                    onClick={() => togglePeriod(item.value)}
                  >
                    {item.label}
                  </button>
                );
              })}
            </div>
          </>
        ) : (
          <CountryChips
            countries={countries}
            selected={selected}
            onToggle={toggleCountry}
            onAll={() => setSelected(countries.map((c) => c.code))}
          />
        )}
      </section>

      {error ? <div className="alert alert-error">{error}</div> : null}

      <section className="panel">
        <div className="chart-head">
          <div>
            <h2>
              {view === "curve"
                ? `${evolution?.country_name ?? curveCountry} yield curve shift`
                : view === "history"
                  ? `${fmtTenor(tenor)} yield history`
                  : "Spread vs Bund"}
            </h2>
            <p className="muted">
              {view === "curve"
                ? evolution?.as_of
                  ? `Today (${fmtDate(evolution.as_of)}) vs historical snapshots · 6M–50Y`
                  : "Selected state curve evolution"
                : view === "spread"
                  ? `As of ${fmtDate(spreads?.as_of)}`
                  : compare?.as_of
                    ? `As of ${fmtDate(compare.as_of)}`
                    : "Selected snapshot"}
            </p>
          </div>
        </div>
        {chart ? (
          <Chart option={chart} height={360} />
        ) : (
          <div className="empty">{loading ? "Loading comparison…" : "No data."}</div>
        )}
      </section>

      <section className="panel">
        <div className="chart-head">
          <div>
            <h2>
              {view === "curve"
                ? `${evolution?.country_name ?? curveCountry} ladder changes`
                : "Comparison table"}
            </h2>
            <p className="muted">
              {view === "curve"
                ? "Yield change in bps (Today minus past) and historical yield per maturity"
                : "Yield changes are cumulative versus today"}
            </p>
          </div>
        </div>

        {view === "curve" ? (
          evolution && evolution.rows.length > 0 ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Maturity</th>
                    <th className="num">
                      Today
                      {evolution.as_of ? (
                        <div className="th-sub">{fmtDate(evolution.as_of)}</div>
                      ) : null}
                    </th>
                    {historicalSnapshots.map((snap) => (
                      <th key={snap.period} className="num">
                        {snap.label}
                        <div className="th-sub">
                          {snap.as_of ? fmtDate(snap.as_of) : "No data"}
                        </div>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {evolution.rows.map((row) => (
                    <tr key={row.tenor_months}>
                      <td className="strong">{fmtCurveTenor(row.tenor_months)}</td>
                      <td className="num strong">{fmtPct(row.current_ytm)}</td>
                      {historicalSnapshots.map((snap) => {
                        const chg = row.changes_bps[snap.period];
                        const pastVal = row.values[snap.period];
                        return (
                          <td key={snap.period} className="num">
                            <div className={changeClass(chg)}>{fmtBps(chg)}</div>
                            <div className="cell-sub">{fmtPct(pastVal)}</div>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="empty">
              {loading ? "Loading curve history…" : "No curve data for this state."}
            </div>
          )
        ) : compare && compare.rows.length > 0 ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Country</th>
                  <th className="num">Yield</th>
                  <th className="num">Spread vs DE</th>
                  <th className="num">Δ1M</th>
                  <th className="num">Δ3M</th>
                  <th className="num">Δ6M</th>
                  <th className="num">Δ12M</th>
                </tr>
              </thead>
              <tbody>
                {compare.rows.map((row) => (
                  <tr key={row.country_code}>
                    <td>
                      <span className="country-cell">
                        <span className="country-code">{row.country_code}</span>
                        <span className="hide-sm">{row.country_name}</span>
                      </span>
                    </td>
                    <td className="num strong">{fmtPct(row.ytm)}</td>
                    <td className="num">
                      <span className={changeClass(row.spread_vs_base_bps)}>
                        {fmtBps(row.spread_vs_base_bps)}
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
                    <td className="num">
                      <span className={changeClass(row.change_12m_bps)}>
                        {fmtBps(row.change_12m_bps)}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="empty">Select at least one country.</div>
        )}
      </section>
    </div>
  );
}
