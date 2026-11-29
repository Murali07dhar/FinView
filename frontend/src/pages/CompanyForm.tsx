import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, ApiError, useApi } from "../api";
import { Card, Field, Loading, Notice, Page, useCanEdit } from "../components/ui";
import type { Company } from "../types";

const EMPTY = {
  name: "", industry: "", sector: "", industry_class: "", country: "", currency: "", fye_month: "", fye_day: "",
  ticker: "", description: "", reporting_basis: "", eps_basis: "diluted", ni_ocf_years: "2", operating_margin_threshold_pp: "",
};
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

export default function CompanyForm() {
  const { id } = useParams();
  const navigate = useNavigate();
  const canEdit = useCanEdit();
  const existing = useApi<Company>(id ? `/companies/${id}` : null);
  const [form, setForm] = useState(EMPTY);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!id) { setForm(EMPTY); return; }
    const c = existing.data as unknown as Record<string, unknown> | undefined;
    if (c) setForm(Object.fromEntries(Object.keys(EMPTY).map((k) => [k, String(c[k] ?? "")])) as typeof EMPTY);
  }, [id, existing.data]);

  if (!canEdit) return <Page title="Company"><Notice kind="warn">Your role is read-only.</Notice></Page>;
  if (id && !existing.data) return <Loading error={existing.error} />;

  const bind = (k: keyof typeof EMPTY) => ({
    value: form[k], onChange: (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value }),
  });
  const text = (k: keyof typeof EMPTY, label: string, required = true, hint?: string) => (
    <Field label={label} error={errors[k]} hint={hint}><input required={required} {...bind(k)} /></Field>
  );
  return (
    <Page title={id ? `Edit ${existing.data!.name}` : "Add Company"}>
      <form onSubmit={(e) => {
        e.preventDefault(); setBusy(true); setError(""); setErrors({});
        const body = { ...form, fye_month: Number(form.fye_month), fye_day: Number(form.fye_day), ni_ocf_years: Number(form.ni_ocf_years),
          operating_margin_threshold_pp: form.operating_margin_threshold_pp || null };
        api<Company>(id ? `/companies/${id}` : "/companies", id ? "PUT" : "POST", body).then(
          (c) => navigate(id ? `/companies/${c.id}` : `/statements/${c.id}`),
          (x: ApiError) => { setError(x.message); setErrors(Object.fromEntries(x.errors.map((i) => [i.field, i.message]))); setBusy(false); });
      }}>
        <Card title="Company details">
          <div className="form-grid">
            {text("name", "Company name")}
            {text("ticker", "Stock ticker (if applicable)", false)}
            {text("industry", "Industry")}
            {text("sector", "Sector")}
            <Field label="Company type" error={errors.industry_class} hint="Ratios are withheld for banks, NBFCs and insurers.">
              <select required {...bind("industry_class")}><option value="">Choose…</option>
                <option value="non_financial">Non-financial operating company</option><option value="bank">Bank</option>
                <option value="nbfc">NBFC</option><option value="insurance">Insurance company</option></select>
            </Field>
            {text("country", "Country")}
            {text("currency", "Currency", true, "3-letter code, e.g. INR or USD")}
            <Field label="Reporting preference" error={errors.reporting_basis}>
              <select required {...bind("reporting_basis")}><option value="">Choose…</option><option value="consolidated">Consolidated</option><option value="standalone">Standalone</option></select>
            </Field>
            <Field label="Financial year-end month" error={errors.fye_month}>
              <select required {...bind("fye_month")}><option value="">Choose…</option>{MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}</select>
            </Field>
            <Field label="Financial year-end day" error={errors.fye_day || errors.request} hint="FY2025 is the year ending in calendar 2025.">
              <input required type="number" min={1} max={31} {...bind("fye_day")} />
            </Field>
          </div>
          <Field label="Company description" error={errors.description}><textarea rows={3} {...bind("description")} /></Field>
        </Card>
        <Card title="Analysis settings">
          <p className="muted">The specification leaves these definitions open, so they are explicit choices per company.</p>
          <div className="form-grid">
            <Field label="EPS used for EPS CAGR"><select {...bind("eps_basis")}><option value="diluted">Diluted</option><option value="basic">Basic</option></select></Field>
            <Field label="Years that make 'net income consistently exceeds OCF'"><input type="number" min={1} max={10} {...bind("ni_ocf_years")} /></Field>
            <Field label="Operating-margin decline threshold (percentage points)" error={errors.operating_margin_threshold_pp}
              hint="Optional. Blank: every decline is described, none is labelled significant."><input inputMode="decimal" {...bind("operating_margin_threshold_pp")} /></Field>
          </div>
        </Card>
        {error && <Notice kind="error">{error}</Notice>}
        <div className="row end">
          <button type="button" className="ghost" onClick={() => navigate(-1)}>Cancel</button>
          <button className="primary" disabled={busy}>{id ? "Save changes" : "Create company"}</button>
        </div>
      </form>
    </Page>
  );
}
