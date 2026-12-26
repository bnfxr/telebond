import type { EChartsOption } from "echarts";
import type {
  CompareSeries,
  CurveSeries,
  CurveSnapshot,
  SpreadRow,
} from "../types";
import { countryColor } from "./countries";
import { fmtCurveTenor, fmtDate } from "./format";

export const PALETTE = [
  "#4f8cff",
  "#f6c85f",
  "#4ecdc4",
  "#ff6b6b",
  "#a78bfa",
  "#34d399",
  "#fb923c",
  "#e879f9",
];

export function isDarkTheme(): boolean {
  return document.documentElement.dataset.theme !== "light";
}

function dateAxisFormatter(dates: string[]): (value: string) => string {
  if (dates.length < 2) return (value: string) => value;
  const startYear = Number(dates[0].slice(0, 4));
  const endYear = Number(dates[dates.length - 1].slice(0, 4));
  const spanYears = endYear - startYear;
  if (spanYears >= 5) return (value: string) => value.slice(0, 4);
  if (spanYears >= 1) return (value: string) => value.slice(0, 7);
  return (value: string) => value.slice(5);
}

export function baseOption(): EChartsOption {
  const dark = isDarkTheme();
  const text = dark ? "#c7cde0" : "#334155";
  const muted = dark ? "#7d879f" : "#64748b";
  const grid = dark ? "rgba(148,163,184,0.16)" : "rgba(100,116,139,0.16)";
  return {
    backgroundColor: "transparent",
    textStyle: { color: text, fontFamily: "Inter, system-ui, sans-serif" },
    grid: { left: 48, right: 20, top: 40, bottom: 44, containLabel: true },
    tooltip: {
      trigger: "axis",
      backgroundColor: dark ? "#151b2e" : "#ffffff",
      borderColor: grid,
      textStyle: { color: text, fontSize: 12 },
      valueFormatter: (value) =>
        typeof value === "number" ? `${value.toFixed(3)}%` : "—",
    },
    legend: {
      top: 0,
      textStyle: { color: muted, fontSize: 11 },
      itemWidth: 14,
      itemHeight: 8,
    },
  };
}

export function curveOption(series: CurveSeries[]): EChartsOption {
  const base = baseOption();
  const tenors = Array.from(
    new Set(
      series.flatMap((item) => item.points.map((point) => point.tenor_months)),
    ),
  ).sort((a, b) => a - b);

  return {
    ...base,
    xAxis: {
      type: "category",
      name: "Maturity",
      nameTextStyle: { color: "#7d879f" },
      data: tenors.map(fmtCurveTenor),
      boundaryGap: false,
      splitLine: { show: true, lineStyle: { color: "rgba(148,163,184,0.12)" } },
      axisLine: { lineStyle: { color: "rgba(148,163,184,0.3)" } },
      axisLabel: {
        color: "#7d879f",
        interval: 0,
      },
    },
    yAxis: {
      type: "value",
      name: "Yield",
      nameTextStyle: { color: "#7d879f" },
      scale: true,
      axisLabel: { color: "#7d879f", formatter: "{value}%" },
      splitLine: { lineStyle: { color: "rgba(148,163,184,0.16)" } },
    },
    series: series.map((item) => {
      const byTenor = new Map(
        item.points.map((point) => [point.tenor_months, point.ytm]),
      );
      const color = countryColor(item.country_code);
      return {
        name: item.country_name,
        type: "line",
        smooth: 0.25,
        connectNulls: true,
        symbol: "circle",
        symbolSize: 6,
        data: tenors.map((tenor) => byTenor.get(tenor) ?? null),
        lineStyle: { width: 2 },
        itemStyle: { color },
      };
    }),
  };
}

export function curveEvolutionOption(snapshots: CurveSnapshot[]): EChartsOption {
  const base = baseOption();
  const activeSnapshots = snapshots.filter((snap) => snap.points.length > 0);
  const tenors = Array.from(
    new Set(
      activeSnapshots.flatMap((snap) =>
        snap.points.map((point) => point.tenor_months),
      ),
    ),
  ).sort((a, b) => a - b);

  return {
    ...base,
    xAxis: {
      type: "category",
      name: "Maturity",
      nameTextStyle: { color: "#7d879f" },
      data: tenors.map(fmtCurveTenor),
      boundaryGap: false,
      splitLine: { show: true, lineStyle: { color: "rgba(148,163,184,0.12)" } },
      axisLine: { lineStyle: { color: "rgba(148,163,184,0.3)" } },
      axisLabel: {
        color: "#7d879f",
        interval: 0,
      },
    },
    yAxis: {
      type: "value",
      name: "Yield",
      nameTextStyle: { color: "#7d879f" },
      scale: true,
      axisLabel: { color: "#7d879f", formatter: "{value}%" },
      splitLine: { lineStyle: { color: "rgba(148,163,184,0.16)" } },
    },
    series: activeSnapshots.map((snap, index) => {
      const byTenor = new Map(
        snap.points.map((point) => [point.tenor_months, point.ytm]),
      );
      const isToday = snap.period === "today";
      const label = snap.as_of
        ? `${snap.label} (${fmtDate(snap.as_of)})`
        : snap.label;
      return {
        name: label,
        type: "line",
        smooth: 0.25,
        connectNulls: true,
        symbol: "circle",
        symbolSize: isToday ? 7 : 5,
        data: tenors.map((tenor) => byTenor.get(tenor) ?? null),
        lineStyle: {
          width: isToday ? 3 : 2,
          type: isToday ? "solid" : "dashed",
        },
        itemStyle: { color: PALETTE[index % PALETTE.length] },
      };
    }),
  };
}

export function historyOption(series: CompareSeries[]): EChartsOption {
  const base = baseOption();
  const dates = Array.from(
    new Set(series.flatMap((item) => item.points.map((point) => point.date))),
  ).sort();
  return {
    ...base,
    xAxis: {
      type: "category",
      data: dates,
      boundaryGap: false,
      axisLabel: {
        color: "#7d879f",
        formatter: dateAxisFormatter(dates),
      },
      axisLine: { lineStyle: { color: "rgba(148,163,184,0.3)" } },
    },
    yAxis: {
      type: "value",
      name: "Yield",
      nameTextStyle: { color: "#7d879f" },
      scale: true,
      axisLabel: { color: "#7d879f", formatter: "{value}%" },
      splitLine: { lineStyle: { color: "rgba(148,163,184,0.16)" } },
    },
    series: series.map((item) => {
      const byDate = new Map(item.points.map((point) => [point.date, point.ytm]));
      return {
        name: item.country_name,
        type: "line",
        smooth: true,
        connectNulls: true,
        showSymbol: false,
        data: dates.map((date) => byDate.get(date) ?? null),
        lineStyle: { width: 2 },
        itemStyle: { color: countryColor(item.country_code) },
      };
    }),
  };
}

export function bondHistoryOption(
  history: { date: string; price: number; ytm: number }[],
  metric: "ytm" | "price",
): EChartsOption {
  const base = baseOption();
  const dates = history.map((point) => point.date);
  return {
    ...base,
    xAxis: {
      type: "category",
      data: dates,
      boundaryGap: false,
      axisLabel: {
        color: "#7d879f",
        formatter: dateAxisFormatter(dates),
      },
      axisLine: { lineStyle: { color: "rgba(148,163,184,0.3)" } },
    },
    yAxis: {
      type: "value",
      name: metric === "ytm" ? "Yield" : "Price",
      nameTextStyle: { color: "#7d879f" },
      scale: true,
      axisLabel: {
        color: "#7d879f",
        formatter: metric === "ytm" ? "{value}%" : "{value}",
      },
      splitLine: { lineStyle: { color: "rgba(148,163,184,0.16)" } },
    },
    series: [
      {
        name: metric === "ytm" ? "Yield" : "Clean price",
        type: "line",
        smooth: true,
        showSymbol: false,
        data: history.map((point) => (metric === "ytm" ? point.ytm : point.price)),
        lineStyle: { width: 2, color: metric === "ytm" ? "#4f8cff" : "#f6c85f" },
        areaStyle:
          metric === "ytm"
            ? { color: "rgba(79,140,255,0.12)" }
            : { color: "rgba(246,200,95,0.12)" },
      },
    ],
  };
}

export function spreadOption(rows: SpreadRow[]): EChartsOption {
  const base = baseOption();
  return {
    ...base,
    xAxis: {
      type: "category",
      data: rows.map((row) => row.country_code),
      axisLabel: { color: "#7d879f" },
      axisLine: { lineStyle: { color: "rgba(148,163,184,0.3)" } },
    },
    yAxis: {
      type: "value",
      name: "Spread (bp)",
      nameTextStyle: { color: "#7d879f" },
      axisLabel: { color: "#7d879f" },
      splitLine: { lineStyle: { color: "rgba(148,163,184,0.16)" } },
    },
    tooltip: {
      ...base.tooltip,
      trigger: "item",
      valueFormatter: (value) => `${Number(value).toFixed(1)} bp`,
    },
    series: [
      {
        type: "bar",
        data: rows.map((row) => {
          const value = row.spread_vs_base_bps ?? 0;
          return {
            value,
            itemStyle: { color: value >= 0 ? "#ff6b6b" : "#34d399" },
          };
        }),
        itemStyle: { borderRadius: [4, 4, 0, 0] },
        barMaxWidth: 34,
      },
    ],
  };
}
