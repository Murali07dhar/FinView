export interface User { id: number; email: string; name: string; role: "admin" | "analyst" | "viewer"; is_active: boolean }

export interface Company {
  id: number; name: string; industry: string; sector: string; industry_class: string; country: string; currency: string;
  fye_month: number; fye_day: number; ticker: string; description: string; reporting_basis: Basis;
  eps_basis: string; ni_ocf_years: number; operating_margin_threshold_pp: string | null; is_sample: boolean;
  years: Record<Basis, number[]>; classification_hint: string | null;
  updated_at: string; statements_updated_at: string | null; last_analysed_at: string | null;
}
export type Basis = "consolidated" | "standalone";

export interface Field {
  key: string; label: string; statement: string; section: string; kind: string; non_negative: boolean; help: string;
}
export interface FormulaMeta {
  id: string; name: string; category: string; unit: string; expression: string; inputs: string[];
  edge_cases: string; scope: string; version: string; assumptions: string[];
}
export interface Meta {
  fields: Field[]; units: Record<string, string>; bases: Basis[]; data_natures: string[];
  declarations: Record<string, { options: string[]; default: string; label: string }>; formulas: FormulaMeta[];
}

export interface Source {
  version_id?: number; version_no?: number; fiscal_year?: number; source_ref?: string; filing_date?: string | null;
  filing_vintage?: number | null; data_nature?: string; entry_method?: string; entered_by?: string; entered_at?: string;
  restated_later?: boolean; version_count?: number; market_data_id?: number; as_of?: string; estimate_label?: string;
}
export interface Input {
  key: string; label: string; fiscal_year: number | null; role: string; status: string; raw_value: string | null;
  reporting_unit: string; value: string | null; unit: string; currency: string; source: Source;
}
export interface Result {
  formula_id: string; name: string; category: string; expression: string; formula_version: string; unit: string;
  currency: string; fiscal_year: number; start_year: number | null; basis: string; status: "ok" | "na" | "nm";
  value: string | null; display: string; reason: string | null; estimated: boolean; method: string | null;
  inputs: Input[]; steps: { label: string; expression: string; value: string; unit: string }[];
  assumptions: string[]; warnings: string[];
}
export type Metric = FormulaMeta & { results: Record<string, Result> };

export interface Risk {
  rule_id: string; title: string; type: string; years: number[]; detected: string; figures: Result[]; why: string;
  limitations: string; sources: Source[]; estimated: boolean;
}
export interface PeriodInfo extends Source {
  period_end: string; currency: string; unit: string; declarations: Record<string, string>;
}
export interface Analysis {
  basis: Basis; view: string; available_years: number[]; years: number[]; gaps: number[]; notices: string[];
  engine_version: string; metrics: Metric[]; growth: Result[]; valuation: Result[]; valuation_year: number | null;
  risks: Risk[]; risks_not_evaluated: { rule_id: string; years: number[]; reason: string }[];
  missing_data: { fiscal_year: number; fields: { key: string; label: string }[] }[];
  industry_warning: string | null; display_unit: string; currencies: string[]; periods: PeriodInfo[];
  statements: { key: string; label: string; statement: string; kind: string;
    values: Record<string, { status: string; value: string | null }> }[];
  market: null | { id: number; as_of: string; source: string; currency: string; share_price: string | null;
    market_cap: string | null; market_cap_unit: string; expected_eps: string | null; expected_eps_label: string };
  assumptions: { text: string; formulas: string[] }[]; methodology_limitations: string[];
}
export interface CompareRow {
  formula_id: string; name: string; category: string; unit: string; a: Result; b: Result; change: string | null;
  percent_change: string | null; percent_change_status: string | null; direction: string | null;
  reading: string | null; notes: string[];
}
export interface Version extends Source {
  id: number; currency: string; unit: string; share_unit: string; period_end: string; change_note: string;
  declarations: Record<string, string>;
  values: Record<string, { status: string; amount: string | null; note: string }>;
}
export interface PeriodRecord { id: number; fiscal_year: number; basis: Basis; versions: Version[] }
export interface Issue { field: string; message: string }
