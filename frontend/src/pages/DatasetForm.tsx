import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api";
import { Card, Field, Notice, Tabs, useAppContext } from "../components/ui";
import { title } from "../format";
import type { Basis, Company, Issue, PeriodRecord } from "../types";

type Entry = { amount: string; status: string; note: string };
const STATEMENTS: [string, string][] = [["balance_sheet", "Balance Sheet"], ["profit_loss", "Profit & Loss"], ["cash_flow", "Cash Flow"], ["opening", "Opening balances"]];
const STATUS: [string, string][] = [["missing", "Missing"], ["value", "Value"], ["estimated", "Estimated"], ["not_applicable", "Not applicable"], ["not_meaningful", "Not meaningful"]];
const OPTION_LABELS: Record<string, string> = {
  entered: "Use the EBIT I enter", pbt_plus_interest: "Derive: PBT + Interest (includes Other Income)",
  pbt_plus_interest_less_other_income: "Derive: PBT + Interest − Other Income",
  excluded: "Excluded", included: "Included", not_stated: "Not stated",
  separate: "Separate, no overlap", current_in_short_term: "Current portion in Short-Term",
  current_in_long_term: "Current portion in Long-Term", yes: "Yes", no: "No",
};

export default function DatasetForm({ company, periods, initial, onSaved }: {
  company: Company; periods: PeriodRecord[]; initial?: PeriodRecord; onSaved: () => void;
}) {
  const { meta } = useAppContext();
  const defaults = Object.fromEntries(Object.entries(meta.declarations).map(([k, d]) => [k, d.default]));
  const blank: Record<string, string> = { fiscal_year: "", basis: company.reporting_basis, currency: company.currency, unit: "", share_unit: "",
    data_nature: "", source_ref: "", filing_date: "", filing_vintage: "", period_end: "", change_note: "", ...defaults };
  const [form, setForm] = useState(blank);
  const [values, setValues] = useState<Record<string, Entry>>({});
  const [baseId, setBaseId] = useState<number | null>(null);
  const [tab, setTab] = useState("balance_sheet");
  const [issues, setIssues] = useState<{ errors: Issue[]; warnings: Issue[] }>({ errors: [], warnings: [] });
  const [message, setMessage] = useState<{ kind: "ok" | "error" | "info"; text: string }>();
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = (p: PeriodRecord) => {
    const v = p.versions[p.versions.length - 1];
    setForm({ ...blank, ...v.declarations, fiscal_year: String(p.fiscal_year), basis: p.basis, currency: v.currency, unit: v.unit,
      share_unit: v.share_unit, data_nature: v.data_nature!, source_ref: v.source_ref!, filing_date: v.filing_date ?? "",
      filing_vintage: String(v.filing_vintage ?? ""), period_end: v.period_end, change_note: "" });
    setValues(Object.fromEntries(Object.entries(v.values).map(([k, x]) => [k, { amount: x.amount ?? "", status: x.status, note: x.note }])));
    setBaseId(v.id); setDirty(false); setIssues({ errors: [], warnings: [] });
    setMessage({ kind: "info", text: `Editing FY${p.fiscal_year} ${p.basis}. Saving creates version ${v.version_no! + 1}; earlier versions are kept.` });
  };
  useEffect(() => { if (initial) load(initial); /* eslint-disable-next-line */ }, []);
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const existing = periods.find((p) => String(p.fiscal_year) === form.fiscal_year && p.basis === (form.basis as Basis));
  const unloaded = existing && baseId !== existing.versions[existing.versions.length - 1].id;
  const set = (k: string, v: string) => {
    setForm({ ...form, [k]: v }); setDirty(true);
    if (k === "fiscal_year" || k === "basis") setBaseId(null);
  };
  const entry = (k: string): Entry => values[k] ?? { amount: "", status: "missing", note: "" };
  const setEntry = (k: string, patch: Partial<Entry>) => {
    const next = { ...entry(k), ...patch };
    if (patch.amount !== undefined) {
      if (patch.amount.trim() === "") next.status = "missing";
      else if (!["value", "estimated"].includes(next.status)) next.status = "value";
    }
    if (patch.status && !["value", "estimated"].includes(patch.status)) next.amount = "";
    setValues({ ...values, [k]: next }); setDirty(true);
  };
  const body = () => ({
    meta: form, base_version_id: baseId,
    values: Object.fromEntries(Object.entries(values).filter(([, e]) => e.status !== "missing" || e.note)
      .map(([k, e]) => [k, { status: e.status, amount: e.amount.trim() || null, note: e.note }])),
  });
  const submit = (save: boolean) => {
    setBusy(true); setMessage(undefined);
    api<{ errors?: Issue[]; warnings: Issue[]; version_no?: number; version_id?: number }>(
      `/companies/${company.id}/datasets${save ? "" : "/validate"}`, "POST", body()).then((r) => {
      setIssues({ errors: r.errors ?? [], warnings: r.warnings });
      if (save) {
        setBaseId(r.version_id!); setDirty(false); setForm((f) => ({ ...f, change_note: "" }));
        setMessage({ kind: "ok", text: `Saved version ${r.version_no} for FY${form.fiscal_year}.` }); onSaved();
      } else setMessage(r.errors?.length ? { kind: "error", text: "Please fix the errors listed below." } : { kind: "ok", text: "Validation passed. Nothing has been saved yet." });
    }, (e: ApiError) => { setIssues({ errors: e.errors, warnings: e.warnings }); setMessage({ kind: "error", text: e.message }); })
      .finally(() => setBusy(false));
  };

  const errorFor = (k: string) => issues.errors.find((i) => i.field === k)?.message;
  const select = (k: string, label: string, options: readonly string[], hint?: string) => (
    <Field label={label} error={errorFor(k)} hint={hint}>
      <select value={form[k]} onChange={(e) => set(k, e.target.value)}>
        <option value="">Choose…</option>{options.map((o) => <option key={o} value={o}>{OPTION_LABELS[o] ?? title(o)}</option>)}
      </select>
    </Field>
  );
  const input = (k: string, label: string, type = "text", hint?: string) => (
    <Field label={label} error={errorFor(k)} hint={hint}><input type={type} value={form[k]} onChange={(e) => set(k, e.target.value)} /></Field>
  );
  const fields = meta.fields.filter((f) => f.statement === tab);
  const sections = [...new Set(fields.map((f) => f.section))];
  const count = (s: string) => meta.fields.filter((f) => f.statement === s && entry(f.key).status !== "missing").length;
  const units = Object.keys(meta.units);

  return (
    <>
      <Card title="Dataset details">
        <div className="form-grid">
          {input("fiscal_year", "Financial year", "number", "Calendar year in which the period ends")}
          {select("basis", "Reporting basis", meta.bases)}
          {input("currency", "Reporting currency")}
          {select("unit", "Reporting unit (money)", units, "Never inferred from the size of the numbers")}
          {select("share_unit", "Unit for share counts", units)}
          {select("data_nature", "Figures are", meta.data_natures)}
          {input("source_ref", "Source document or filing reference")}
          {input("filing_date", "Filing date (if available)", "date")}
          {input("filing_vintage", "Filing year (vintage)", "number")}
          {input("period_end", "Period end date", "date", "Blank: company financial year-end")}
          {existing && input("change_note", "Reason for this change (required)")}
        </div>
        <h3>Accounting declarations</h3>
        <div className="form-grid">
          {Object.entries(meta.declarations).map(([k, d]) => <div key={k}>{select(k, d.label, d.options)}</div>)}
        </div>
      </Card>
      {unloaded && existing && (
        <Notice kind="warn">FY{existing.fiscal_year} {existing.basis} already has data.{" "}
          <button className="link" onClick={() => { if (!dirty || Object.keys(values).length === 0 || confirm("Replace what you have typed with the saved figures?")) load(existing); }}>Load the current version to edit it</button></Notice>
      )}
      <Card>
        <Tabs tabs={STATEMENTS.map(([k, l]) => [k, `${l} (${count(k)})`] as [string, string])} value={tab} onChange={setTab} />
        <p className="muted small">Enter costs and CapEx as positive amounts. A blank field is Missing, which is different from 0.
          Money is in the reporting unit above; per-share figures are in plain currency.
          {tab === "opening" && " Opening balances are optional: use them only when the prior year is not recorded, or to override it."}
          {tab === "profit_loss" && " Gross Profit, EBITDA, Total Debt and Free Cash Flow are derived by the calculation engine."}</p>
        {sections.map((s) => (
          <fieldset key={s}>
            <legend>{s}</legend>
            <div className="entry-grid">
              {fields.filter((f) => f.section === s).map((f) => {
                const e = entry(f.key);
                return (
                  <div key={f.key} className={`entry ${errorFor(f.key) ? "bad" : ""}`}>
                    <label htmlFor={f.key}>{f.label}{f.kind !== "money" && <em> ({f.kind === "shares" ? "share unit" : "per share"})</em>}</label>
                    <div className="entry-row">
                      <input id={f.key} inputMode="decimal" value={e.amount} placeholder={e.status === "missing" ? "—" : ""}
                        disabled={e.status.startsWith("not_")} onChange={(x) => setEntry(f.key, { amount: x.target.value })} />
                      <select aria-label={`${f.label} status`} value={e.status} onChange={(x) => setEntry(f.key, { status: x.target.value })}>
                        {STATUS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                      </select>
                    </div>
                    {(e.status === "estimated" || e.note) && <input className="note" placeholder="Note on this figure" value={e.note} onChange={(x) => setEntry(f.key, { note: x.target.value })} />}
                    {f.help && <small>{f.help}</small>}
                    {errorFor(f.key) && <small className="error-text">{errorFor(f.key)}</small>}
                  </div>
                );
              })}
            </div>
          </fieldset>
        ))}
      </Card>
      {message && <Notice kind={message.kind}>{message.text} {message.kind === "ok" && !dirty && <Link to={`/analysis/${company.id}`}>View analysis</Link>}</Notice>}
      {issues.errors.length > 0 && <Notice kind="error"><b>Errors</b><ul>{issues.errors.map((i, n) => <li key={n}>{i.message} <small>({i.field})</small></li>)}</ul></Notice>}
      {issues.warnings.length > 0 && <Notice kind="warn"><b>Warnings (saving is allowed)</b><ul>{issues.warnings.map((i, n) => <li key={n}>{i.message}</li>)}</ul></Notice>}
      <div className="row end sticky">
        <button className="ghost" disabled={busy} onClick={() => submit(false)}>Validate only</button>
        <button className="primary" disabled={busy || !!unloaded} onClick={() => submit(true)}>Save financial year</button>
      </div>
    </>
  );
}
