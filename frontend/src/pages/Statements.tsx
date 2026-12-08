import { useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { api, useApi } from "../api";
import { Card, CompanyNav, ConfirmDelete, Loading, Modal, Notice, Page, SampleBadge, Table, Tabs, useAppContext, useCanEdit, useIsAdmin } from "../components/ui";
import { num, title, when } from "../format";
import type { Company, PeriodRecord, Version } from "../types";
import DatasetForm from "./DatasetForm";
import ImportPanel from "./ImportPanel";
import MarketPanel from "./MarketPanel";

function ConfirmNoPreference({ period, onClose, onDone }: { period: PeriodRecord; onClose: () => void; onDone: () => void }) {
  const [ticked, setTicked] = useState(false);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Modal title={`FY${period.fiscal_year} ${period.basis}: no preference share capital`} onClose={onClose}>
      <p>This records Preference Share Capital as a reported <b>zero</b>, together with your name and the time. It is your statement from the filing, never an inference: it is saved as a new version and written to the audit log.</p>
      <p><label className="inline"><input type="checkbox" checked={ticked} onChange={(e) => setTicked(e.target.checked)} /> I confirm that no preference share capital was issued by this company.</label></p>
      <label>Note (optional, for example the note number)<input maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} /></label>
      {error && <Notice kind="error">{error}</Notice>}
      <div className="row end">
        <button className="ghost" onClick={onClose}>Cancel</button>
        <button className="primary" disabled={!ticked || busy} onClick={() => {
          setBusy(true);
          api(`/periods/${period.id}/confirm-no-preference-capital`, "POST", { confirmed: true, note }).then(onDone, (e: Error) => { setError(e.message); setBusy(false); });
        }}>Record confirmation</button>
      </div>
    </Modal>
  );
}

type Tab = "years" | "entry" | "import" | "market";

function VersionTable({ period }: { period: PeriodRecord }) {
  const { meta } = useAppContext();
  const keys = meta.fields.filter((f) => period.versions.some((v) => v.values[f.key] && v.values[f.key].status !== "missing"));
  const cell = (v: Version, key: string) => {
    const x = v.values[key];
    if (!x || x.status === "missing") return "Missing";
    if (x.amount === null) return title(x.status);
    return `${num(x.amount, v.currency, 6)}${x.status === "estimated" ? " (est.)" : ""}`;
  };
  return (
    <>
      <p className="muted small">Figures exactly as recorded, in each version's own unit. Versions are never overwritten.</p>
      <Table compact>
        <thead><tr><th>Field</th>{period.versions.map((v) => <th key={v.id} className="n">Version {v.version_no}</th>)}</tr></thead>
        <tbody>
          {([["Currency", (v) => v.currency], ["Unit", (v) => v.unit], ["Share unit", (v) => v.share_unit], ["Nature", (v) => title(v.data_nature!)],
            ["Source", (v) => v.source_ref!], ["Filing date", (v) => v.filing_date ?? "—"], ["Filing year", (v) => String(v.filing_vintage ?? "—")],
            ["Period end", (v) => v.period_end], ["Entered", (v) => `${when(v.entered_at)} · ${v.entered_by} (${v.entry_method})`],
            ["Change note", (v) => v.change_note || "—"],
            ["Preference capital confirmation", (v) => v.confirmations?.preference_capital ? `None issued, confirmed by ${v.confirmations.preference_capital.confirmed_by} on ${v.confirmations.preference_capital.confirmed_at.slice(0, 10)}` : "—"]] as [string, (v: Version) => string][]).map(([label, get]) => (
            <tr key={label} className="meta-row"><td>{label}</td>{period.versions.map((v) => <td key={v.id} className="n">{get(v)}</td>)}</tr>
          ))}
          {keys.map((f) => {
            const cells = period.versions.map((v) => cell(v, f.key));
            return <tr key={f.key}><td>{f.label}</td>{cells.map((c, i) => <td key={i} className={`n ${i > 0 && c !== cells[i - 1] ? "changed" : ""}`}>{c}</td>)}</tr>;
          })}
        </tbody>
      </Table>
    </>
  );
}

export default function Statements() {
  const { id } = useParams();
  const [params, setParams] = useSearchParams();
  const company = useApi<Company>(`/companies/${id}`);
  const periods = useApi<PeriodRecord[]>(`/companies/${id}/periods`);
  const canEdit = useCanEdit();
  const isAdmin = useIsAdmin();
  const [shown, setShown] = useState<number>();
  const [doomed, setDoomed] = useState<PeriodRecord>();
  const [confirming, setConfirming] = useState<PeriodRecord>();
  const archivedYears = useApi<PeriodRecord[]>(isAdmin ? `/companies/${id}/periods?include_archived=true` : null);
  const [restoreError, setRestoreError] = useState("");
  const [editing, setEditing] = useState<{ period?: PeriodRecord; key: number }>({ key: 0 });
  const tab = (params.get("tab") as Tab) || "years";
  const setTab = (t: Tab) => setParams(t === "years" ? {} : { tab: t });
  const c = company.data;
  if (!c || !periods.data) return <Loading error={company.error || periods.error} />;
  const reload = () => { periods.reload(); company.reload(); archivedYears.reload(); };
  const tabs: [Tab, string][] = [["years", "Financial years"]];
  if (canEdit) tabs.push(["entry", "Enter or edit"], ["import", "Import file"]);
  tabs.push(["market", "Market data"]);
  const sorted = [...periods.data].sort((a, b) => a.basis.localeCompare(b.basis) || b.fiscal_year - a.fiscal_year);
  return (
    <Page title="Financial Statements" sub={<>{c.name} {c.is_sample && <SampleBadge />}</>}>
      <CompanyNav company={c} current="statements" />
      <Tabs tabs={tabs} value={tab} onChange={(t) => { if (t === "entry") setEditing((e) => ({ key: e.key + 1 })); setTab(t); }} />
      {tab === "years" && (
        <Card>
          {sorted.length === 0 ? <p className="muted">No financial years recorded. Use “Enter or edit” or “Import file”.</p> : (
            <Table>
              <thead><tr><th>Year</th><th>Basis</th><th>Versions</th><th>Current nature</th><th>Unit</th><th>Source</th><th>Last modified</th><th></th></tr></thead>
              <tbody>{sorted.map((p) => {
                const v = p.versions[p.versions.length - 1];
                return (
                  <tr key={p.id}>
                    <td>FY{p.fiscal_year}</td><td>{title(p.basis)}</td><td>{p.versions.length}</td><td>{title(v.data_nature!)}</td>
                    <td>{v.currency} {v.unit}</td><td>{v.source_ref}</td><td>{when(v.entered_at)}</td>
                    <td className="n nowrap">
                      <button className="link" onClick={() => setShown(shown === p.id ? undefined : p.id)}>{shown === p.id ? "Hide" : "View"}</button>
                      {canEdit && <>
                        <button className="link" onClick={() => { setEditing((e) => ({ period: p, key: e.key + 1 })); setTab("entry"); }}>Edit</button>
                        {!v.confirmations?.preference_capital && !(v.values.preference_capital?.amount && Number(v.values.preference_capital.amount) !== 0) &&
                          <button className="link" title="Record Preference Share Capital as a confirmed zero" onClick={() => setConfirming(p)}>Confirm no preference shares</button>}
                        {isAdmin && <button className="link danger-text" onClick={() => setDoomed(p)}>Archive</button>}
                      </>}
                    </td>
                  </tr>
                );
              })}</tbody>
            </Table>
          )}
        </Card>
      )}
      {tab === "years" && isAdmin && archivedYears.data && archivedYears.data.some((p) => p.archived_at) && (
        <Card title="Archived years (administrators only)">
          <p className="muted">Archived years are excluded from analysis. All their versions are kept.</p>
          {restoreError && <p className="error-text" role="alert">{restoreError}</p>}
          <Table>
            <thead><tr><th>Year</th><th>Basis</th><th>Versions</th><th>Archived by</th><th>Archived</th><th></th></tr></thead>
            <tbody>{archivedYears.data.filter((p) => p.archived_at).map((p) => (
              <tr key={p.id}><td>FY{p.fiscal_year}</td><td>{title(p.basis)}</td><td>{p.versions.length}</td><td>{p.archived_by}</td><td>{when(p.archived_at!)}</td>
                <td className="n"><button className="link" onClick={() => api(`/periods/${p.id}/restore`, "POST").then(() => { setRestoreError(""); reload(); archivedYears.reload(); }, (e: Error) => setRestoreError(e.message))}>Restore</button></td></tr>
            ))}</tbody>
          </Table>
        </Card>
      )}
      {tab === "years" && shown && periods.data.some((p) => p.id === shown) && (() => {
        const p = periods.data.find((x) => x.id === shown)!;
        return <Card title={`FY${p.fiscal_year} ${p.basis}: version history`}><VersionTable period={p} /></Card>;
      })()}
      {tab === "entry" && canEdit && <DatasetForm key={editing.key} company={c} periods={periods.data} initial={editing.period} onSaved={reload} />}
      {tab === "import" && canEdit && <ImportPanel company={c} onImported={reload} />}
      {tab === "market" && <MarketPanel company={c} />}
      {confirming && <ConfirmNoPreference period={confirming} onClose={() => setConfirming(undefined)} onDone={() => { setConfirming(undefined); reload(); }} />}
      {doomed && <ConfirmDelete title={`Archive FY${doomed.fiscal_year} ${doomed.basis}`} expected={`FY${doomed.fiscal_year}`} action="Archive year" onClose={() => setDoomed(undefined)}
        warning={`The year is removed from analysis. All ${doomed.versions.length} version(s), including originally reported figures, are kept and an administrator can restore it.`}
        onConfirm={async () => { await api(`/periods/${doomed.id}`, "DELETE", { confirm: `FY${doomed.fiscal_year}` }); setDoomed(undefined); reload(); }} />}
    </Page>
  );
}
