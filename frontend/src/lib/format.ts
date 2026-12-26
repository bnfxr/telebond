export function fmtPct(value: number | null | undefined, digits = 3): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${value.toFixed(digits)}%`;
}

export function fmtPrice(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toFixed(2);
}

export function fmtBps(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(1)} bp`;
}

export function fmtNum(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toFixed(digits);
}

export function fmtDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(`${value}T00:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export function fmtDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function fmtTenor(months: number | null | undefined): string {
  if (months === null || months === undefined) return "—";
  if (months === 6) return "6M";
  if (months % 12 === 0) return `${months / 12}Y`;
  return `${months}M`;
}

export function fmtCurveTenor(months: number): string {
  if (months === 6) return "6M";
  if (months % 12 === 0) return `${months / 12}Y`;
  if (months >= 12) return `${Math.round(months / 12)}Y`;
  return `${months}M`;
}

export function changeClass(value: number | null | undefined): string {
  if (value === null || value === undefined || value === 0) return "flat";
  return value > 0 ? "up" : "down";
}

export function periodLabel(period: string): string {
  switch (period) {
    case "today":
      return "Today";
    case "1m":
      return "1M ago";
    case "3m":
      return "3M ago";
    case "6m":
      return "6M ago";
    case "12m":
    case "1y":
      return "1Y ago";
    case "2y":
      return "2Y ago";
    case "5y":
      return "5Y ago";
    case "10y":
      return "10Y ago";
    case "20y":
      return "20Y ago";
    default:
      return period;
  }
}
