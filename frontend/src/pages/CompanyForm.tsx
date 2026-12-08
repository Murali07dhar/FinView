import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, ApiError, useApi } from "../api";
import { Card, Field, Loading, Notice, Page, useCanEdit } from "../components/ui";
import type { ClassificationLists, Company, Segment } from "../types";

const EMPTY = {
  name: "", industry: "", sector: "", industry_class: "", country: "", currency: "", fye_month: "", fye_day: "",
  ticker: "", description: "", reporting_basis: "", eps_basis: "diluted", ni_ocf_years: "2", operating_margin_threshold_pp: "",
  sub_industry: "", exchange: "", listing_status: "", manufacturer_flag: "", sector_notes: "",
  incremental_roic_years: "3", incremental_roic_min_base_pct: "", roic_loss_treatment: "na",
};
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

export default function CompanyForm() {
  const { id } = useParams();
  const navigate = useNavigate();
  const canEdit = useCanEdit();
  const existing = useApi<Company>(id ? `/companies/${id}` : null);
  const [form, setForm] = useState(EMPTY);
  const [segments, setSegments] = useState<Segment[]>([]);
  const lists = useApi<ClassificationLists>("/classification").data;
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!id) { setForm(EMPTY); setSegments([]); return; }
    const c = existing.data as unknown as Record<string, unknown> | undefined;
    if (c) setSegments((existing.data!.segment_mix ?? []).map((s) => ({ ...s })));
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
          operating_margin_threshold_pp: form.operating_margin_threshold_pp || null,
          incremental_roic_years: Number(form.incremental_roic_years), incremental_roic_min_base_pct: form.incremental_roic_min_base_pct || null,
          segment_mix: segments.filter((s) => s.name.trim() || s.share_percent.trim()) };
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
          <Field label="Business description" error={errors.description} hint="What the company does. Used later to find comparable companies."><textarea rows={3} {...bind("description")} /></Field>
        </Card>
        <Card title="Classification">
          <p className="muted">Optional, but needed for peer comparison and for choosing which scores apply. Nothing is guessed: a blank stays blank.</p>
          <div className="form-grid">
            <Field label="Sub-industry" error={errors.sub_industry}
              hint={existing.data?.sub_industry_unlisted ? "The saved value is no longer on the list. Choose a current one." : "Chosen from a controlled list."}>
              <select {...bind("sub_industry")}><option value="">Not stated</option>
                {existing.data?.sub_industry_unlisted && <option value={existing.data.sub_industry}>{existing.data.sub_industry} (not on list)</option>}
                {lists && Object.entries(lists.sub_industry_groups).map(([group, items]) => <optgroup key={group} label={group}>{items.map((x) => <option key={x}>{x}</option>)}</optgroup>)}</select>
            </Field>
            <Field label="Listing status" error={errors.listing_status}>
              <select {...bind("listing_status")}><option value="">Not stated</option>{lists && Object.entries(lists.listing_statuses).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            </Field>
            <Field label="Exchange" error={errors.exchange} hint="For example NSE, BSE, NYSE. Leave blank if unlisted."><input maxLength={60} {...bind("exchange")} /></Field>
            <Field label="Manufacturer?" error={errors.manufacturer_flag} hint="With the listing status, decides which Altman variant applies. Never guessed: if blank, the Altman score says it cannot be chosen.">
              <select {...bind("manufacturer_flag")}><option value="">Not stated</option>{lists && Object.entries(lists.manufacturer_flags).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            </Field>
          </div>
          <h3>Segment mix <small>(share of revenue, percent)</small></h3>
          {errors.segment_mix && <p className="error-text" role="alert">{errors.segment_mix}</p>}
          {segments.map((s, i) => (
            <div className="row" key={i}>
              <input aria-label={`Segment ${i + 1} name`} placeholder="Segment name (free text)" maxLength={120} value={s.name}
                onChange={(e) => setSegments(segments.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} />
              <input aria-label={`Segment ${i + 1} share of revenue`} inputMode="decimal" placeholder="% of revenue" value={s.share_percent}
                onChange={(e) => setSegments(segments.map((x, j) => (j === i ? { ...x, share_percent: e.target.value } : x)))} />
              <button type="button" className="ghost" onClick={() => setSegments(segments.filter((_, j) => j !== i))}>Remove</button>
            </div>
          ))}
          <button type="button" className="ghost" disabled={segments.length >= 20} onClick={() => setSegments([...segments, { name: "", share_percent: "" }])}>Add segment</button>
          <p className="muted small">Shares may add up to less than 100; they are never padded.</p>
        </Card>
        <Card title="Sector caveat notes">
          <Field label="Notes printed in section 15 of the report" error={errors.sector_notes}
            hint="For example how a jewellery retailer funds gold, or customer deposit schemes. One paragraph per line."><textarea rows={4} maxLength={3000} {...bind("sector_notes")} /></Field>
        </Card>
        <Card title="Analysis settings">
          <p className="muted">The specification leaves these definitions open, so they are explicit choices per company.</p>
          <div className="form-grid">
            <Field label="EPS used for EPS CAGR"><select {...bind("eps_basis")}><option value="diluted">Diluted</option><option value="basic">Basic</option></select></Field>
            <Field label="Years that make 'net income consistently exceeds OCF'"><input type="number" min={1} max={10} {...bind("ni_ocf_years")} /></Field>
            <Field label="Operating-margin decline threshold (percentage points)" error={errors.operating_margin_threshold_pp}
              hint="Optional. Blank: every decline is described, none is labelled significant."><input inputMode="decimal" {...bind("operating_margin_threshold_pp")} /></Field>
            <Field label="Incremental ROIC window (years)" error={errors.incremental_roic_years}
              hint="Compares year t with year t minus this many years. Owner decision D7 is pending: 3 is a starting value."><input type="number" min={1} max={10} {...bind("incremental_roic_years")} /></Field>
            <Field label="Incremental ROIC: flag as low confidence below this change in invested capital (% of starting capital)" error={errors.incremental_roic_min_base_pct}
              hint="Optional. Blank: only a zero or falling invested capital is flagged. No threshold is assumed."><input inputMode="decimal" {...bind("incremental_roic_min_base_pct")} /></Field>
            <Field label="ROIC when pre-tax income is zero or negative" error={errors.roic_loss_treatment}
              hint="Owner decision D8 is pending, so the default is N/A. The alternative applies no tax (NOPAT = EBIT); no statutory rate is ever assumed.">
              <select {...bind("roic_loss_treatment")}><option value="na">Not available (default)</option><option value="no_tax">NOPAT equals EBIT, no tax applied</option></select>
            </Field>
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
