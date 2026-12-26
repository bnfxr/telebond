import { useCallback, useEffect, useState } from "react";
import { About } from "./components/About";
import { BondDetail } from "./components/BondDetail";
import { Compare } from "./components/Compare";
import { Ladder } from "./components/Ladder";
import { api } from "./lib/api";
import { fmtDate } from "./lib/format";
import type { Country, MetaResponse } from "./types";

type Tab = "ladder" | "compare" | "about";

const TABS: { value: Tab; label: string }[] = [
  { value: "ladder", label: "Ladder" },
  { value: "compare", label: "Compare" },
  { value: "about", label: "About" },
];

function initTelegram() {
  const webApp = window.Telegram?.WebApp;
  if (!webApp) {
    const dark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    return;
  }
  webApp.ready();
  webApp.expand();
  const scheme = webApp.colorScheme ?? "dark";
  document.documentElement.dataset.theme = scheme;

  const params = webApp.themeParams ?? {};
  const map: Record<string, string> = {
    bg_color: "--tg-bg",
    secondary_bg_color: "--tg-surface",
    text_color: "--tg-text",
    hint_color: "--tg-hint",
    button_color: "--tg-accent",
    button_text_color: "--tg-accent-text",
    link_color: "--tg-link",
  };
  for (const [key, cssVar] of Object.entries(map)) {
    const value = params[key];
    if (value) document.documentElement.style.setProperty(cssVar, value);
  }
  if (params.bg_color) webApp.setBackgroundColor?.(params.bg_color);
  if (params.bg_color) webApp.setHeaderColor?.(params.bg_color);
}

export default function App() {
  const [tab, setTab] = useState<Tab>("ladder");
  const [selectedIsin, setSelectedIsin] = useState<string | null>(null);
  const [countries, setCountries] = useState<Country[]>([]);
  const [meta, setMeta] = useState<MetaResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    initTelegram();
    let cancelled = false;
    Promise.all([api.countries(), api.meta()])
      .then(([countryList, metaResponse]) => {
        if (cancelled) return;
        setCountries(countryList);
        setMeta(metaResponse);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const handleBack = useCallback(() => setSelectedIsin(null), []);

  useEffect(() => {
    const back = window.Telegram?.WebApp?.BackButton;
    if (!back) return;
    if (selectedIsin) {
      back.show();
      back.onClick(handleBack);
      return () => back.offClick(handleBack);
    }
    back.hide();
  }, [selectedIsin, handleBack]);

  const userName = window.Telegram?.WebApp?.initDataUnsafe?.user?.first_name;

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">TB</div>
          <div>
            <div className="brand-name">TeleBond</div>
            <div className="brand-sub">Euro sovereigns</div>
          </div>
        </div>

        <nav className="tabs" aria-label="Sections">
          {TABS.map((item) => (
            <button
              key={item.value}
              type="button"
              className={tab === item.value && !selectedIsin ? "tab tab-active" : "tab"}
              onClick={() => {
                setTab(item.value);
                setSelectedIsin(null);
              }}
            >
              {item.label}
            </button>
          ))}
        </nav>

        <div className="topbar-meta">
          {userName ? <span className="muted">{userName}</span> : null}
          <span className={`live-dot ${error ? "live-dot-error" : ""}`} />
        </div>
      </header>

      {error ? <div className="alert alert-error">{error}</div> : null}

      <main>
        {selectedIsin ? (
          <BondDetail isin={selectedIsin} onBack={handleBack} />
        ) : countries.length === 0 ? (
          <div className="panel empty">Loading markets…</div>
        ) : tab === "ladder" ? (
          <Ladder countries={countries} onSelectBond={setSelectedIsin} />
        ) : tab === "compare" ? (
          <Compare countries={countries} />
        ) : (
          <About meta={meta} countries={countries} />
        )}
      </main>

      <footer className="footer">
        <span>
          {meta?.data_source ? `Source: ${meta.data_source}` : "Source: —"} ·{" "}
          {meta?.first_quote_date && meta?.last_quote_date
            ? `${fmtDate(meta.first_quote_date)} – ${fmtDate(meta.last_quote_date)}`
            : meta?.last_quote_date
              ? `Last quote ${fmtDate(meta.last_quote_date)}`
              : "No data"}
        </span>
        <span>Not investment advice</span>
      </footer>
    </div>
  );
}
