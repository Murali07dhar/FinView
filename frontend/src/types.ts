export interface User { id: number; email: string; name: string; role: "admin" | "analyst" | "viewer"; is_active: boolean }

export interface Company {
  id: number; name: string; industry: string; sector: string; industry_class: string; country: string; currency: string;
  fye_month: number; fye_day: number; ticker: string; description: string; reporting_basis: Basis;
  eps_basis: string; ni_ocf_years: number; operating_margin_threshold_pp: string | null; is_sample: boolean;
  years: Record<Basis, number[]>; classification_hint: string | null;
  updated_at: string; statements_updated_at: string | null; last_analysed_at: string | null;
  archived_at?: string | null; archived_by?: string | null;
  sub_industry: string; exchange: string; listing_status: string; manufacturer_flag: string;
  segment_mix: Segment[]; sector_notes: string; sub_industry_unlisted: boolean;
  incremental_roic_years: number; incremental_roic_min_base_pct: string | null; roic_loss_treatment: "na" | "no_tax";
}
export interface Segment { name: string; share_percent: string }
export interface ClassificationLists {
  sub_industry_groups: Record<string, string[]>; listing_statuses: Record<string, string>; manufacturer_flags: Record<string, string>;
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
  confirmation?: { kind: string; confirmed_by: string; confirmed_at: string };
}
export interface Result {
  formula_id: string; name: string; category: string; expression: string; formula_version: string; unit: string;
  currency: string; fiscal_year: number; start_year: number | null; basis: string; status: "ok" | "na" | "nm";
  value: string | null; display: string; reason: string | null; estimated: boolean; method: string | null;
  inputs: Input[]; steps: { label: string; expression: string; value: string; unit: string }[];
  assumptions: string[]; warnings: string[];
  low_confidence?: boolean; low_confidence_reasons?: string[]; citation?: string; variant?: string;
}
export type Metric = FormulaMeta & { results: Record<string, Result> };

export interface ScoreComponent {
  id: string; label: string; formula: string; unit: string; status: string; reason: string | null;
  value: string | null; weight: string | null; contribution: string | null;
}
export interface PiotroskiSignal {
  id: string; name: string; rule: string; status: "pass" | "fail" | "not_evaluable"; detail: string | null; reason: string | null;
  values: { label: string; value: string | null; unit: string }[];
}
export interface ScoreResult extends Result {
  kind: "score" | "decomposition"; variant: string; gated: boolean; withheld: boolean; citation: string;
  components: ScoreComponent[]; signals: PiotroskiSignal[]; zone: null | { name: string; lower: string; upper: string; source: string };
  reconciliation: null | { statement: string; exact: boolean; net_income: string; average_equity: string; average_total_assets: string; roe_percent: string; residual: string };
  cutoff: null | { value: string; relation: string; note: string }; extreme_note: string | null;
  evaluable: number | null; passed: number | null; driver: string | null;
}
export interface ScoreSet {
  id: string; name: string; kind: "score" | "decomposition"; variant: string; unit: string; expression: string; inputs: string[];
  edge_cases: string; citation: string; version: string; assumptions: string[]; results: Record<string, ScoreResult>;
}

export interface Risk {
  rule_id: string; title: string; type: string; years: number[]; detected: string; figures: Result[]; why: string;
  limitations: string; sources: Source[]; estimated: boolean;
  movements?: { formula_id: string; rule_id: string; measure: string; short: string; direction: "declined" | "improved" | "unchanged" | "not_evaluated";
    from?: string; to?: string; reason?: string }[];
}
export interface Disclosures {
  debt_scope_note: string;
  debt_like: { key: string; label: string; values: Record<string, { status: string; value: string | null }> }[];
  current_liabilities: { fiscal_year: number; currency: string; current_liabilities: string | null; captured: string | null; remainder: string | null;
    state: string; not_recorded: string[]; notes: string[]; estimated: boolean;
    lines: { key: string; label: string; status: string; value: string | null; counted: boolean; note: string }[] }[];
}
export interface PeriodInfo extends Source {
  period_end: string; currency: string; unit: string; declarations: Record<string, string>;
}
export interface Analysis {
  basis: Basis; view: string; available_years: number[]; years: number[]; gaps: number[]; notices: string[];
  engine_version: string; metrics: Metric[]; growth: Result[]; valuation: Result[]; scores: ScoreSet[]; valuation_year: number | null;
  market_checks: { code: string; level: string; message: string }[];
  risks: Risk[]; risks_not_evaluated: { rule_id: string; years: number[]; reason: string }[];
  missing_data: { fiscal_year: number; fields: { key: string; label: string }[] }[];
  industry_warning: string | null; display_unit: string; currencies: string[]; periods: PeriodInfo[];
  statements: { key: string; label: string; statement: string; kind: string;
    values: Record<string, { status: string; value: string | null }> }[];
  market: null | { id: number; as_of: string; source: string; currency: string; share_price: string | null;
    market_cap: string | null; market_cap_unit: string; expected_eps: string | null; expected_eps_label: string };
  assumptions: { text: string; formulas: string[] }[]; methodology_limitations: string[]; disclosures: Disclosures;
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
  confirmations: Record<string, { kind: string; confirmed_by: string; confirmed_at: string }>;
}
export interface PeriodRecord { id: number; fiscal_year: number; basis: Basis; versions: Version[]; archived_at?: string | null; archived_by?: string | null }
export interface Issue { field: string; message: string }
