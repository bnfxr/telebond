export const COUNTRY_COLORS: Record<string, string> = {
  IT: "#4f8cff",
  DE: "#f6c85f",
  FR: "#4ecdc4",
  ES: "#ff6b6b",
  GR: "#a78bfa",
  BE: "#34d399",
  AT: "#fb923c",
  NL: "#e879f9",
};

export const ALL_COUNTRY_CODES = ["IT", "DE", "FR", "ES", "GR", "BE", "AT", "NL"];

export function countryColor(code: string): string {
  return COUNTRY_COLORS[code] ?? "#8b93a7";
}
