import { fmtDate, fmtDateTime } from "../lib/format";
import type { Country, MetaResponse } from "../types";

export function About({
  meta,
  countries,
}: {
  meta: MetaResponse | null;
  countries: Country[];
}) {
  return (
    <div className="stack">
      <section className="panel about-hero">
        <div>
          <div className="eyebrow">TeleBond</div>
          <h1>Euro government bond ladder, in Telegram.</h1>
          <p className="muted">
            Ladder snapshots, yield history and country comparisons for eight euro-area
            sovereign markets. Built as a personal research tool.
          </p>
        </div>
        <div className="source-pill">
          <span className="dot" />
          Source: {meta?.data_source ?? "fixtures"}
        </div>
      </section>

      <section className="stat-grid">
        <div className="stat-card">
          <div className="stat-label">History start</div>
          <div className="stat-value">{fmtDate(meta?.first_curve_date ?? meta?.first_quote_date)}</div>
          <div className="stat-hint">Euro-era archive</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Latest data</div>
          <div className="stat-value">{fmtDate(meta?.last_curve_date ?? meta?.last_quote_date)}</div>
          <div className="stat-hint">Daily close snapshot</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Bonds</div>
          <div className="stat-value">{meta?.bonds ?? "—"}</div>
          <div className="stat-hint">{(meta?.quotes ?? 0).toLocaleString()} quotes stored</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Last ingestion</div>
          <div className="stat-value small">{fmtDateTime(meta?.last_run)}</div>
          <div className="stat-hint">{meta?.last_run_status ?? "—"}</div>
        </div>
      </section>

      <section className="panel">
        <h2>Coverage</h2>
        <p className="muted">
          Maturity range 6M–50Y (official central-bank feeds cover up to 30Y). Historical
          series available from 2001.
        </p>
        <div className="coverage-grid">
          {countries.map((country) => (
            <div key={country.code} className="coverage-item">
              <span className="country-code">{country.code}</span>
              <span>{country.name}</span>
              <span className="muted">{country.currency}</span>
            </div>
          ))}
        </div>
      </section>

      <section className="panel">
        <h2>Data and disclaimer</h2>
        <p>
          In <code>official</code> mode, yields are sourced directly from official central
          banks: Deutsche Bundesbank (DE 6M–30Y), Banque de France Webstat (FR 1Y–30Y),
          Banco de España (ES 6M–15Y daily + 30Y monthly), Banca d&apos;Italia (IT 6M/1Y
          BOT + 3Y/5Y/10Y/30Y BTP), and the ECB Data Portal (10Y baseline for all 8
          countries from 2001).
        </p>
        <p className="muted">
          This is not investment advice. Verify every number against the official source
          before making decisions.
        </p>
      </section>
    </div>
  );
}
