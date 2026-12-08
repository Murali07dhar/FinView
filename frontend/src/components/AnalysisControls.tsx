import { useSearchParams } from "react-router-dom";
import { query, useApi } from "../api";
import { UNIT_SIZE, title } from "../format";
import type { Analysis, Company } from "../types";

/** Analysis selection kept in the URL so views can be shared and reports match the screen. */
export function useSelection(id: string) {
  const [params, setParams] = useSearchParams();
  const company = useApi<Company>(`/companies/${id}`);
  const selection = Object.fromEntries(["basis", "view", "start", "end", "valuation_year", "market_id"].map((k) => [k, params.get(k)]));
  const qs = query(selection);
  const analysis = useApi<Analysis>(`/companies/${id}/analysis${qs}`);
  const set = (patch: Record<string, string>) => {
    const next = new URLSearchParams(params);
    Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    setParams(next, { replace: true });
  };
  const fmt = {
    currency: analysis.data?.currencies.at(-1) ?? company.data?.currency ?? "",
    unit: params.get("unit") || analysis.data?.display_unit || "absolute",
  };
  return { company, analysis, params, set, qs, fmt, selection };
}

export function Controls({ s }: { s: ReturnType<typeof useSelection> }) {
  const a = s.analysis.data;
  const basis = s.params.get("basis") || s.company.data?.reporting_basis || "consolidated";
  const years = a?.available_years ?? [];
  const yearSelect = (key: "start" | "end", label: string, fallback: number | undefined) => (
    <label>{label}<select aria-label={label} value={s.params.get(key) ?? fallback ?? ""} onChange={(e) => s.set({ [key]: e.target.value })}>
      {years.map((y) => <option key={y} value={y}>FY{y}</option>)}</select></label>
  );
  return (
    <div className="filters no-print">
      <label>Basis<select aria-label="Basis" value={basis} onChange={(e) => s.set({ basis: e.target.value, start: "", end: "", valuation_year: "" })}>
        <option value="consolidated">Consolidated</option><option value="standalone">Standalone</option></select></label>
      <label>Figures<select aria-label="Figures" value={s.params.get("view") || "latest"} onChange={(e) => s.set({ view: e.target.value })}>
        <option value="latest">Latest saved versions</option><option value="original">As originally reported</option></select></label>
      {yearSelect("start", "From", years[0])}
      {yearSelect("end", "To", years.at(-1))}
      <label>Show money in<select aria-label="Show money in" value={s.fmt.unit} onChange={(e) => s.set({ unit: e.target.value })}>
        {Object.keys(UNIT_SIZE).map((u) => <option key={u} value={u}>{title(u)}</option>)}</select></label>
    </div>
  );
}
