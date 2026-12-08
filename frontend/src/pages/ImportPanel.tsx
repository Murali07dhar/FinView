import { useState } from "react";
import { Link } from "react-router-dom";
import { api, useApi } from "../api";
import { Card, Notice, Table } from "../components/ui";
import { title } from "../format";
import type { Company, Issue } from "../types";

interface Batch { id: number; filename: string; headers: string[]; row_count: number; sample: string[][]; mapping: Record<string, string | null> }
interface Row {
  row: number; fiscal_year: number | null; basis: string; currency: string; unit: string; data_nature: string; action: string;
  errors: Issue[]; warnings: Issue[]; lost_fields: string[]; values: Record<string, { status: string; amount: string | null }>;
}
interface Preview { mapping_errors: string[]; rows: Row[]; can_commit: boolean; token: string | null; needs_acknowledgement: boolean }
const GROUPS: Record<string, string> = { metadata: "Dataset details", balance_sheet: "Balance Sheet", profit_loss: "Profit & Loss", cash_flow: "Cash Flow", opening: "Opening balances" };

export default function ImportPanel({ company, onImported }: { company: Company; onImported: () => void }) {
  const targets = useApi<{ key: string; label: string; group: string }[]>("/import/targets");
  const [batch, setBatch] = useState<Batch>();
  const [mapping, setMapping] = useState<Record<string, string | null>>({});
  const [preview, setPreview] = useState<Preview>();
  const [ack, setAck] = useState(false);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const [busy, setBusy] = useState(false);
  const run = (p: Promise<unknown>) => { setBusy(true); setError(""); return p.catch((e: Error) => setError(e.message)).finally(() => setBusy(false)); };
  const upload = (file: File) => {
    const data = new FormData();
    data.append("file", file);
    setBatch(undefined); setPreview(undefined); setDone("");
    run(api<Batch>(`/companies/${company.id}/imports`, "POST", data).then((b) => { setBatch(b); setMapping(b.mapping); }));
  };
  return (
    <>
      <Card title="1. Choose a file">
        <p>CSV (UTF-8) or Excel .xlsx, one row per financial year and basis. <a href="/api/import/template.csv">Download the CSV template</a>.</p>
        <p className="muted small">Cells: blank = Missing · <code>NA</code> = Not applicable · <code>NM</code> = Not meaningful · <code>E:125.5</code> = Estimated.
          Spreadsheet formulas are not accepted; paste values. Only the first worksheet is read.</p>
        <input type="file" accept=".csv,.xlsx" aria-label="Statement file" disabled={busy}
          onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = ""; }} />
      </Card>
      {error && <Notice kind="error">{error}</Notice>}
      {done && <Notice kind="ok">{done} <Link to={`/analysis/${company.id}`}>View analysis</Link></Notice>}
      {batch && targets.data && (
        <Card title={`2. Map columns — ${batch.filename} (${batch.row_count} row(s))`}>
          <p className="muted small">Only exact name matches are pre-filled. Map or ignore every other column.</p>
          <div className="scroll tall"><Table compact>
            <thead><tr><th>Column in file</th><th>First rows</th><th>Financial field</th></tr></thead>
            <tbody>{[...batch.headers].map((h, i) => ({ h, i })).sort((a, b) => Number(!!batch.mapping[a.h]) - Number(!!batch.mapping[b.h])).map(({ h, i }) => (
              <tr key={h} className={mapping[h] ? "" : "attention"}>
                <td>{h}</td><td className="muted">{batch.sample.map((r) => r[i] || "∅").join(" | ")}</td>
                <td><select aria-label={`Map ${h}`} value={mapping[h] ?? ""} onChange={(e) => { setMapping({ ...mapping, [h]: e.target.value || null }); setPreview(undefined); }}>
                  <option value="">— choose —</option><option value="__ignore__">Ignore this column</option>
                  {Object.entries(GROUPS).map(([g, label]) => <optgroup key={g} label={label}>{targets.data!.filter((t) => t.group === g).map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}</optgroup>)}
                </select></td>
              </tr>
            ))}</tbody>
          </Table></div>
          <label className="check">Reason for updating financial years that already exist
            <input className="grow" value={note} onChange={(e) => { setNote(e.target.value); setPreview(undefined); }} placeholder="Required for updates unless the file has a change_note column" /></label>
          <div className="row end">
            <button className="primary" disabled={busy} onClick={() => run(api<Preview>(`/imports/${batch.id}/preview`, "POST", { mapping, change_note: note }).then((p) => { setPreview(p); setAck(false); }))}>Preview and validate</button>
          </div>
        </Card>
      )}
      {batch && preview && (
        <Card title="3. Review and confirm">
          {preview.mapping_errors.map((m) => <Notice key={m} kind="error">{m}</Notice>)}
          {preview.rows.length > 0 && <Table>
            <thead><tr><th>File row</th><th>Year</th><th>Basis</th><th>Unit</th><th>Nature</th><th>Action</th><th>Validation</th></tr></thead>
            <tbody>{preview.rows.map((r) => (
              <tr key={r.row}>
                <td>{r.row}</td><td>{r.fiscal_year ? `FY${r.fiscal_year}` : "?"}</td><td>{r.basis}</td><td>{r.currency} {r.unit}</td><td>{r.data_nature}</td><td>{r.action}</td>
                <td>
                  {r.errors.length === 0 && <span className="ok-text">Valid</span>}
                  {r.errors.map((e, i) => <div key={i} className="error-text">Error · {e.field}: {e.message}</div>)}
                  {r.warnings.map((w, i) => <div key={i} className="warn-text">Warning · {w.message}</div>)}
                  <details><summary>{Object.keys(r.values).length} values</summary>
                    <ul className="small">{Object.entries(r.values).map(([k, v]) => <li key={k}>{k}: {v.amount ?? title(v.status)}{v.status === "estimated" ? " (est.)" : ""}</li>)}</ul></details>
                </td>
              </tr>
            ))}</tbody>
          </Table>}
          {preview.needs_acknowledgement && <label className="check"><input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} />
            I understand that fields listed above as becoming Missing will not be carried into the new version (earlier versions are kept).</label>}
          {!preview.can_commit && <Notice kind="error">Nothing can be imported until every row is valid. Fix the file or mapping and preview again.</Notice>}
          <div className="row end">
            <button className="primary" disabled={busy || !preview.can_commit || (preview.needs_acknowledgement && !ack)}
              onClick={() => run(api<{ imported: number }>(`/imports/${batch.id}/commit`, "POST", { mapping, change_note: note, token: preview.token, acknowledge_replacements: ack })
                .then((r) => { setDone(`Imported ${r.imported} financial year(s).`); setBatch(undefined); setPreview(undefined); onImported(); }))}>
              Confirm import
            </button>
          </div>
        </Card>
      )}
    </>
  );
}
