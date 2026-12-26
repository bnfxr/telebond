import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { bondHistoryOption } from "../lib/charts";
import {
  changeClass,
  fmtBps,
  fmtDate,
  fmtPct,
  fmtPrice,
  fmtTenor,
  periodLabel,
} from "../lib/format";
import type { BondDetail as BondDetailData } from "../types";
import { Chart } from "./Chart";
import { Segmented } from "./Segmented";
import { StatCard } from "./StatCard";

const RANGES = [
  { value: "1m", label: "1M" },
  { value: "3m", label: "3M" },
  { value: "6m", label: "6M" },
  { value: "1y", label: "1Y" },
  { value: "5y", label: "5Y" },
  { value: "10y", label: "10Y" },
  { value: "all", label: "All" },
] as const;

type RangeValue = (typeof RANGES)[number]["value"];

export function BondDetail({
  isin,
  onBack,
}: {
  isin: string;
  onBack: () => void;
}) {
  const [data, setData] = useState<BondDetailData | null>(null);
  const [range, setRange] = useState<RangeValue>("all");
  const [metric, setMetric] = useState<"ytm" | "price">("ytm");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .bond(isin, range)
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
  }, [isin, range]);

  if (loading && !data) {
    return <div className="empty">Loading bond…</div>;
  }
  if (error) {
    return (
      <div className="stack">
        <button type="button" className="btn btn-ghost" onClick={onBack}>
          ← Back
        </button>
        <div className="alert alert-error">{error}</div>
      </div>
    );
  }
  if (!data) {
    return <div className="empty">Bond not found.</div>;
  }

  const bond = data.bond;

  return (
    <div className="stack">
      <section className="panel detail-head">
        <button type="button" className="btn btn-ghost" onClick={onBack}>
          ← Back
        </button>
        <div className="detail-title">
          <div>
            <div className="eyebrow">
              <span className="country-code">{bond.country_code}</span>
              {bond.country_name} · {fmtTenor(bond.tenor_months)}
            </div>
            <h1>{bond.name}</h1>
            <p className="muted">
              {bond.isin} · matures {fmtDate(bond.maturity_date)} · coupon{" "}
              {fmtPct(bond.coupon, 2)}
            </p>
          </div>
        </div>
      </section>

      <section className="stat-grid">
        <StatCard
          label="Yield to maturity"
          value={fmtPct(data.current_ytm)}
          hint={data.as_of ? `As of ${fmtDate(data.as_of)}` : undefined}
        />
        <StatCard label="Clean price" value={fmtPrice(data.current_price)} hint="% of par" />
        <StatCard
          label="Spread vs Bund"
          value={fmtBps(data.spread_vs_de_bps)}
          hint="Same maturity"
          tone={data.spread_vs_de_bps && data.spread_vs_de_bps > 0 ? "up" : "down"}
        />
        <StatCard label="Residual maturity" value={fmtTenor(bond.tenor_months)} hint="Months" />
      </section>

      <section className="panel">
        <div className="chart-head">
          <div>
            <h2>History</h2>
            <p className="muted">Daily close, selected range</p>
          </div>
          <div className="toolbar compact">
            <Segmented value={range} onChange={setRange} options={[...RANGES]} />
            <Segmented
              value={metric}
              onChange={setMetric}
              options={[
                { value: "ytm", label: "Yield" },
                { value: "price", label: "Price" },
              ]}
            />
          </div>
        </div>
        {data.history.length > 0 ? (
          <Chart option={bondHistoryOption(data.history, metric)} height={340} />
        ) : (
          <div className="empty">No history for this range.</div>
        )}
      </section>

      <section className="panel">
        <div className="chart-head">
          <div>
            <h2>Snapshot values</h2>
            <p className="muted">Yield change is cumulative versus today</p>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Period</th>
                <th>Date</th>
                <th className="num">Yield</th>
                <th className="num">Δ Yield</th>
                <th className="num">Price</th>
                <th className="num">Δ Price</th>
              </tr>
            </thead>
            <tbody>
              {data.stats.map((stat) => (
                <tr key={stat.period}>
                  <td>{periodLabel(stat.period)}</td>
                  <td>{fmtDate(stat.date)}</td>
                  <td className="num strong">{fmtPct(stat.ytm)}</td>
                  <td className="num">
                    <span className={changeClass(stat.yield_change_bps)}>
                      {fmtBps(stat.yield_change_bps)}
                    </span>
                  </td>
                  <td className="num">{fmtPrice(stat.price)}</td>
                  <td className="num">
                    <span className={changeClass(stat.price_change_pct)}>
                      {stat.price_change_pct === null
                        ? "—"
                        : `${stat.price_change_pct > 0 ? "+" : ""}${stat.price_change_pct.toFixed(2)}%`}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
