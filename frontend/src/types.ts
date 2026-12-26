export interface Country {
  code: string;
  name: string;
  currency: string;
}

export interface LadderRow {
  isin: string;
  name: string;
  country_code: string;
  country_name: string;
  coupon: number;
  maturity_date: string;
  tenor_months: number;
  price: number | null;
  ytm: number | null;
  spread_vs_de_bps: number | null;
  change_1m_bps: number | null;
  change_3m_bps: number | null;
  change_6m_bps: number | null;
  change_12m_bps: number | null;
  price_change_1m_pct: number | null;
  price_change_3m_pct: number | null;
  price_change_6m_pct: number | null;
  price_change_12m_pct: number | null;
  as_of: string | null;
}

export interface LadderResponse {
  as_of: string | null;
  count: number;
  rows: LadderRow[];
}

export interface PeriodStat {
  period: string;
  date: string | null;
  price: number | null;
  ytm: number | null;
  yield_change_bps: number | null;
  price_change_pct: number | null;
}

export interface BondInfo {
  isin: string;
  name: string;
  country_code: string;
  country_name: string;
  coupon: number;
  maturity_date: string;
  tenor_months: number;
}

export interface BondDetail {
  bond: BondInfo;
  as_of: string | null;
  current_price: number | null;
  current_ytm: number | null;
  spread_vs_de_bps: number | null;
  stats: PeriodStat[];
  history: { date: string; price: number; ytm: number }[];
}

export interface CurvePoint {
  tenor_months: number;
  ytm: number;
}

export interface CurveSeries {
  country_code: string;
  country_name: string;
  points: CurvePoint[];
}

export interface CurveResponse {
  as_of: string | null;
  series: CurveSeries[];
}

export interface CurveSnapshot {
  period: string;
  label: string;
  as_of: string | null;
  points: CurvePoint[];
}

export interface CurveShiftRow {
  tenor_months: number;
  current_ytm: number | null;
  values: Record<string, number | null>;
  changes_bps: Record<string, number | null>;
}

export interface CurveEvolutionResponse {
  country_code: string;
  country_name: string;
  as_of: string | null;
  snapshots: CurveSnapshot[];
  rows: CurveShiftRow[];
}

export interface CompareRow {
  country_code: string;
  country_name: string;
  ytm: number | null;
  spread_vs_base_bps: number | null;
  change_1m_bps: number | null;
  change_3m_bps: number | null;
  change_6m_bps: number | null;
  change_12m_bps: number | null;
}

export interface CompareSeries {
  country_code: string;
  country_name: string;
  points: { date: string; ytm: number }[];
}

export interface CompareResponse {
  base: string;
  tenor_months: number;
  as_of: string | null;
  series: CompareSeries[];
  rows: CompareRow[];
}

export interface SpreadRow {
  country_code: string;
  country_name: string;
  ytm: number | null;
  spread_vs_base_bps: number | null;
}

export interface SpreadResponse {
  base: string;
  tenor_months: number;
  as_of: string | null;
  rows: SpreadRow[];
}

export interface SearchResult {
  isin: string;
  name: string;
  country_code: string;
  country_name: string;
  maturity_date: string;
  tenor_months: number;
}

export interface MetaResponse {
  data_source: string;
  first_quote_date: string | null;
  last_quote_date: string | null;
  first_curve_date: string | null;
  last_curve_date: string | null;
  last_run: string | null;
  last_run_status: string | null;
  bonds: number;
  quotes: number;
  curve_points: number;
}
