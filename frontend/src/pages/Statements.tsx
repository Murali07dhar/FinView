import { useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { api, useApi } from "../api";
import { Card, CompanyNav, ConfirmDelete, Loading, Page, SampleBadge, Table, Tabs, useAppContext, useCanEdit } from "../components/ui";
import { num, title, when } from "../format";
import type { Company, PeriodRecord, Version } from "../types";
import DatasetForm from "./DatasetForm";
import ImportPanel from "./ImportPanel";
import MarketPanel from "./MarketPanel";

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
            ["Change note", (v) => v.change_note || "—"]] as [string, (v: Version) => string][]).map(([label, get]) => (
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
  const [shown, setShown] = useState<number>();
  const [doomed, setDoomed] = useState<PeriodRecord>();
  const [editing, setEditing] = useState<{ period?: PeriodRecord; key: number }>({ key: 0 });
  const tab = (params.get("tab") as Tab) || "years";
  const setTab = (t: Tab) => setParams(t === "years" ? {} : { tab: t });
  const c = company.data;
  if (!c || !periods.data) return <Loading error={company.error || periods.error} />;
  const reload = () => { periods.reload(); company.reload(); };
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
                        <button className="link danger-text" onClick={() => setDoomed(p)}>Delete</button>
                      </>}
                    </td>
                  </tr>
                );
              })}</tbody>
            </Table>
          )}
        </Card>
      )}
      {tab === "years" && shown && periods.data.some((p) => p.id === shown) && (() => {
        const p = periods.data.find((x) => x.id === shown)!;
        return <Card title={`FY${p.fiscal_year} ${p.basis}: version history`}><VersionTable period={p} /></Card>;
      })()}
      {tab === "entry" && canEdit && <DatasetForm key={editing.key} company={c} periods={periods.data} initial={editing.period} onSaved={reload} />}
      {tab === "import" && canEdit && <ImportPanel company={c} onImported={reload} />}
      {tab === "market" && <MarketPanel company={c} />}
      {doomed && <ConfirmDelete title={`Delete FY${doomed.fiscal_year} ${doomed.basis}`} expected={`FY${doomed.fiscal_year}`} onClose={() => setDoomed(undefined)}
        warning={`All ${doomed.versions.length} version(s) of this year, including originally reported figures, will be removed.`}
        onConfirm={async () => { await api(`/periods/${doomed.id}`, "DELETE", { confirm: `FY${doomed.fiscal_year}` }); setDoomed(undefined); reload(); }} />}
    </Page>
  );
}
