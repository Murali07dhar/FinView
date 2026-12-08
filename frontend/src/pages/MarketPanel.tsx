import { useState } from "react";
import { api, ApiError, useApi } from "../api";
import { Card, Field, Loading, Notice, Table, useAppContext, useCanEdit } from "../components/ui";
import { num } from "../format";
import type { Company } from "../types";

interface Entry {
  id: number; as_of: string; currency: string; share_price: string | null; market_cap: string | null; market_cap_unit: string;
  expected_eps: string | null; expected_eps_label: string; source: string; entered_by: string;
}

export default function MarketPanel({ company }: { company: Company }) {
  const { meta } = useAppContext();
  const canEdit = useCanEdit();
  const list = useApi<Entry[]>(`/companies/${company.id}/market`);
  const blank = { as_of: "", currency: company.currency, share_price: "", market_cap: "", market_cap_unit: "", expected_eps: "", expected_eps_label: "", source: "" };
  const [form, setForm] = useState(blank);
  const [error, setError] = useState("");
  const [checks, setChecks] = useState<{ level: string; message: string }[]>([]);
  const input = (k: keyof typeof blank, label: string, type = "text", required = false, hint?: string) => (
    <Field label={label} hint={hint}><input type={type} required={required} value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} /></Field>
  );
  const n = (v: string | null) => (v === null ? "Missing" : num(v, company.currency, 6));
  return (
    <>
      {canEdit && <Card title="Add market data">
        <p className="muted">Kept separately from annual statements. The newest date is used by default.</p>
        <form onSubmit={(e) => {
          e.preventDefault(); setError("");
          api<{ checks: { level: string; message: string }[] }>(`/companies/${company.id}/market`, "POST", { ...form, share_price: form.share_price || null, market_cap: form.market_cap || null, expected_eps: form.expected_eps || null })
            .then((r) => { setChecks((r as { checks: { level: string; message: string }[] }).checks); setForm(blank); list.reload(); }, (x: ApiError) => setError(x.message));
        }}>
          <div className="form-grid">
            {input("as_of", "Market data date", "date", true)}
            {input("currency", "Currency", "text", true)}
            {input("share_price", "Share price (per share)")}
            {input("market_cap", "Market capitalization")}
            <Field label="Market cap unit"><select required value={form.market_cap_unit} onChange={(e) => setForm({ ...form, market_cap_unit: e.target.value })}>
              <option value="">Choose…</option>{Object.keys(meta.units).map((u) => <option key={u}>{u}</option>)}</select></Field>
            {input("expected_eps", "Expected EPS (assumption)", "text", false, "An external estimate or your projection")}
            {input("expected_eps_label", "Estimate description", "text", !!form.expected_eps, "Period and whose estimate")}
            {input("source", "Source of market data", "text", true)}
          </div>
          {error && <Notice kind="error">{error}</Notice>}
          <div className="row end"><button className="primary">Add market data</button></div>
        </form>
        {checks.map((c, i) => <Notice key={i} kind={c.level === "warning" ? "warn" : "info"}>{c.level === "warning" ? "Saved, but please check: " : "Note: "}{c.message}</Notice>)}
      </Card>}
      <Card title="Recorded market data">
        {!list.data ? <Loading error={list.error} /> : list.data.length === 0 ? <p className="muted">None recorded.</p> : (
          <Table>
            <thead><tr><th>Date</th><th className="n">Share price</th><th className="n">Market cap</th><th className="n">Expected EPS (estimate)</th><th>Source</th><th></th></tr></thead>
            <tbody>{list.data.map((m) => (
              <tr key={m.id}><td>{m.as_of}</td><td className="n">{m.currency} {n(m.share_price)}</td><td className="n">{n(m.market_cap)} {m.market_cap !== null && m.market_cap_unit}</td>
                <td className="n">{n(m.expected_eps)}<div className="muted small">{m.expected_eps_label}</div></td><td>{m.source}</td>
                <td className="n">{canEdit && <button className="link danger-text" onClick={() => confirm(`Delete market data dated ${m.as_of}?`) && api(`/market/${m.id}`, "DELETE").then(list.reload, (e: Error) => setError(e.message))}>Delete</button>}</td></tr>
            ))}</tbody>
          </Table>
        )}
      </Card>
    </>
  );
}
