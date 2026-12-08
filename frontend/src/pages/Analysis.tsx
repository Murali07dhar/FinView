import { Fragment, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { query, useApi } from "../api";
import { Controls, useSelection } from "../components/AnalysisControls";
import { SeriesChart } from "../components/Charts";
import { RiskList } from "../components/RiskList";
import { Scores } from "../components/Scores";
import { TraceDrawer, Value } from "../components/Trace";
import { Badge, Card, CompanyNav, Loading, Notice, Page, SampleBadge, Table, Tabs } from "../components/ui";
import { CATEGORY_LABELS, money, num, title, unitLabel, when, yearHead, type MoneyFmt } from "../format";
import type { Analysis as Data, CompareRow, Metric, Result } from "../types";

type Open = (r: Result) => void;
interface P { a: Data; fmt: MoneyFmt; onOpen: Open }
const TABS: [string, string][] = [["ratios", "Ratios"], ["trends", "Trends"], ["compare", "Compare years"], ["valuation", "Valuation"],
  ["scores", "Scores and DuPont"], ["risks", "Risk indicators"], ["missing", "Missing data"], ["history", "Change history"]];

export function MetricTable({ a, metrics, fmt, onOpen, charts = true }: P & { metrics: Metric[]; charts?: boolean }) {
  const [expanded, setExpanded] = useState<string>();
  return (
    <Table>
      <thead><tr><th>Metric</th><th>Unit</th>{a.years.map((y) => <th key={y} className="n">{yearHead(a, y)}</th>)}</tr></thead>
      <tbody>{metrics.map((m) => (
        <Fragment key={m.id}>
          <tr>
            <td>{charts ? <button className="link expand" aria-expanded={expanded === m.id} onClick={() => setExpanded(expanded === m.id ? undefined : m.id)}>
              {expanded === m.id ? "▾" : "▸"} {m.name}</button> : m.name} <span className="muted small">{m.id}</span></td>
            <td className="muted">{m.unit === "currency" ? (a.currencies.length > 1 ? `${fmt.unit}, currency per year` : unitLabel(fmt)) : m.unit === "percent" ? "%" : m.unit === "multiple" ? "times" : m.unit}</td>
            {a.years.map((y) => <td key={y} className="n"><Value r={m.results[y]} fmt={fmt} onOpen={onOpen} /></td>)}
          </tr>
          {expanded === m.id && <tr className="expanded"><td colSpan={a.years.length + 2}>
            <p className="expr">{m.expression}</p><p className="muted small">{m.edge_cases}</p>
            <SeriesChart analysis={a} ids={[m.id]} kind="line" title={m.name} fmt={fmt} />
          </td></tr>}
        </Fragment>
      ))}</tbody>
    </Table>
  );
}

function Ratios(p: P) {
  const [cat, setCat] = useState("liquidity");
  const cats = ["statement", "liquidity", "profitability", "leverage", "efficiency", "growth", "cashflow", "earnings_quality", "shareholder"];
  return (
    <Card>
      <Tabs tabs={cats.map((c) => [c, CATEGORY_LABELS[c]] as [string, string])} value={cat} onChange={setCat} />
      {cat === "growth" ? <Growth {...p} /> : <>
        <MetricTable {...p} metrics={p.a.metrics.filter((m) => m.category === cat)} />
        <p className="small muted">Select a value for its formula, inputs and sources. Select a metric name for its trend. <sup>e</sup> uses estimates · <sup className="flag">!</sup> has warnings · N/A not available · N/M not meaningful.</p>
        {cat === "earnings_quality" && <p className="small muted">A positive Sloan accruals ratio means reported earnings exceed operating cash flow. F10 is the same measure as F8 and is not shown twice.</p>}
        {cat === "shareholder" && <p className="small muted">Payout, retention and sustainable growth are not shown when net income is zero or negative. The sustainable growth rate uses closing equity (Higgins form) and is not a forecast.</p>}
        {cat === "profitability" && <p className="small muted">Incremental ROIC compares the change in NOPAT with the change in invested capital over a window set per company (Edit company). <sup className="flag">?</sup> marks a low-confidence result.</p>}
        {cat === "efficiency" && <p className="small muted">Receivables measures use Revenue as a proxy for Credit Sales. A lower or negative cash conversion cycle is not automatically better or worse.</p>}
      </>}
    </Card>
  );
}

function Growth({ a, fmt, onOpen }: P) {
  return (
    <>
      <p>Compound annual growth between FY{a.years[0]} and FY{a.years.at(-1)}. Change the “From” and “To” years above; at least a 2-year span is required.</p>
      <Table>
        <thead><tr><th>Metric</th><th>Period</th><th className="n">CAGR</th><th>Explanation</th></tr></thead>
        <tbody>{a.growth.map((r) => (
          <tr key={r.formula_id}><td>{r.name} <span className="muted small">{r.formula_id}</span></td><td>FY{r.start_year}–FY{r.fiscal_year}</td>
            <td className="n"><Value r={r} fmt={fmt} onOpen={onOpen} /></td><td className="muted">{r.reason ?? r.warnings.join("; ")}</td></tr>
        ))}</tbody>
      </Table>
    </>
  );
}

function Trends(p: P) {
  const chart = (title: string, ids: string[], kind: "bar" | "line") => <SeriesChart analysis={p.a} fmt={p.fmt} title={title} ids={ids} kind={kind} />;
  return (
    <>
      <div className="grid two">
        {chart("Revenue and profit", ["D01", "D02", "D03", "D05"], "bar")}
        {chart("Margins", ["F11", "F12", "F13", "F14"], "line")}
        {chart("Cash flow", ["D09", "D10", "FCF"], "bar")}
        {chart("Balance sheet", ["D06", "D07", "D08"], "bar")}
        {chart("Returns", ["F15", "F16", "F17", "F18"], "line")}
        {chart("Liquidity", ["F3", "F4", "F5"], "line")}
        {chart("Working-capital days", ["F35", "F36", "F37", "F34"], "line")}
        {chart("Leverage", ["F22", "F23", "F29"], "line")}
      </div>
      <Card title="Statement figures by year" extra={<span className="muted">{unitLabel(p.fmt)}</span>}>
        <MetricTable {...p} charts={false} metrics={p.a.metrics.filter((m) => m.category === "statement" || m.id === "FCF")} />
      </Card>
    </>
  );
}

const READING: Record<string, [string, string]> = {
  improving: ["▲ Conventionally improving", "good"], deteriorating: ["▼ Conventionally deteriorating", "bad"],
  "context-dependent": ["Context-dependent", ""], unchanged: ["Unchanged", ""],
};

function Compare({ a, fmt, onOpen, id, view }: P & { id: string; view: string | null }) {
  const [years, setYears] = useState<[number, number]>([a.available_years.at(-2) ?? a.available_years[0], a.available_years.at(-1)!]);
  const [from, to] = years.map((y, i) => (a.available_years.includes(y) ? y : a.available_years.at(i - 2)!));
  const { data, error } = useApi<{ rows: CompareRow[] }>(`/companies/${id}/compare${query({ a: from, b: to, basis: a.basis, view })}`);
  const pick = (i: 0 | 1, label: string) => (
    <label>{label}<select aria-label={label} value={i ? to : from} onChange={(e) => { const n: [number, number] = [from, to]; n[i] = Number(e.target.value); setYears(n); }}>
      {a.available_years.map((y) => <option key={y} value={y}>FY{y}</option>)}</select></label>
  );
  const change = (r: CompareRow) => {
    if (r.change === null) return "—";
    const v = Number(r.change), sign = v > 0 ? "+" : "";
    if (r.unit === "currency") return sign + money(r.change, fmt);
    return `${sign}${num(v, fmt.currency, 2, 2)}${r.unit === "percent" ? " pp" : r.unit === "days" ? " days" : "x"}`;
  };
  return (
    <Card title="Compare two financial years">
      <div className="filters">{pick(0, "Base year")}{pick(1, "Compared year")}</div>
      <p className="muted small">An increase is not automatically good. An improving / deteriorating reading is given only for the current ratio, profitability, debt-to-equity and interest coverage; read it with the underlying figures.</p>
      {!data ? <Loading error={error} /> : (
        <Table>
          <thead><tr><th>Metric</th><th className="n">FY{from}</th><th className="n">FY{to}</th><th className="n">Change</th><th className="n">% change</th><th>Reading</th></tr></thead>
          <tbody>{Object.keys(CATEGORY_LABELS).map((cat) => {
            const rows = data.rows.filter((r) => r.category === cat);
            return rows.length === 0 ? null : <Fragment key={cat}>
              <tr className="group"><td colSpan={6}>{CATEGORY_LABELS[cat]}</td></tr>
              {rows.map((r) => (
                <tr key={r.formula_id}>
                  <td>{r.name}{r.notes.map((n) => <div key={n} className="small warn-text">{n}</div>)}</td>
                  <td className="n"><Value r={r.a} fmt={fmt} onOpen={onOpen} /></td><td className="n"><Value r={r.b} fmt={fmt} onOpen={onOpen} /></td>
                  <td className="n">{change(r)}</td>
                  <td className="n">{r.unit !== "currency" ? "—" : r.percent_change === null ? (r.percent_change_status === "nm" ? "N/M" : "—") : `${num(r.percent_change, fmt.currency, 2, 2)}%`}</td>
                  <td>{r.reading ? <><Badge tone={READING[r.reading][1]}>{READING[r.reading][0]}</Badge> {r.reading === "context-dependent" && <span className="muted small">{r.direction}</span>}</> : "—"}</td>
                </tr>
              ))}
            </Fragment>;
          })}</tbody>
        </Table>
      )}
    </Card>
  );
}

function Valuation({ a, fmt, onOpen, id, s }: P & { id: string; s: ReturnType<typeof useSelection> }) {
  const list = useApi<{ id: number; as_of: string; source: string }[]>(`/companies/${id}/market`);
  const m = a.market;
  return (
    <Card title="Basic valuation" extra={<Link to={`/statements/${id}?tab=market`}>Manage market data</Link>}>
      {!m && <Notice kind="warn">No market data recorded, so most valuation measures are N/A.</Notice>}
      <div className="filters">
        <label>Market data<select aria-label="Market data" value={s.params.get("market_id") ?? m?.id ?? ""} onChange={(e) => s.set({ market_id: e.target.value })}>
          {list.data?.map((x) => <option key={x.id} value={x.id}>{x.as_of} — {x.source}</option>)}</select></label>
        <label>Financials from<select aria-label="Financials from" value={a.valuation_year ?? ""} onChange={(e) => s.set({ valuation_year: e.target.value })}>
          {a.years.map((y) => <option key={y} value={y}>FY{y}</option>)}</select></label>
      </div>
      {a.market_checks.filter((c) => c.level === "warning").map((c, i) => <Notice key={i} kind="warn">{c.message}</Notice>)}
      {m?.expected_eps && <Notice kind="info"><b>Assumption, not reported data:</b> expected EPS {m.currency} {num(m.expected_eps, m.currency, 6)} — {m.expected_eps_label}.</Notice>}
      <Table>
        <thead><tr><th>Measure</th><th className="n">Result</th><th>Definition</th><th>Explanation</th></tr></thead>
        <tbody>{a.valuation.map((r) => (
          <tr key={r.formula_id}><td>{r.name} <span className="muted small">{r.formula_id}</span>{r.formula_id === "F48" && <> <Badge tone="est">Estimate</Badge></>}</td>
            <td className="n"><Value r={r} fmt={fmt} onOpen={onOpen} /></td><td className="muted">{r.expression}</td><td className="muted">{r.reason ?? r.warnings.join("; ")}</td></tr>
        ))}</tbody>
      </Table>
      <p className="small muted">Currency results are in {a.valuation[0]?.currency} {fmt.unit}. Select Enterprise Value to see every component. No DCF is performed in this version.</p>
    </Card>
  );
}

export function MissingData({ a }: { a: Data }) {
  return (
    <Table>
      <thead><tr><th>Year</th><th>Fields not recorded</th><th>Results unavailable</th></tr></thead>
      <tbody>{a.missing_data.map((m) => {
        const off = a.metrics.filter((x) => x.results[m.fiscal_year]?.status !== "ok");
        return <tr key={m.fiscal_year}><td>FY{m.fiscal_year}</td><td>{m.fields.map((f) => f.label).join(", ") || "None"}</td>
          <td>{off.length === 0 ? "None" : <details><summary>{off.length} metric(s)</summary><ul className="small">{off.map((x) => <li key={x.id}>{x.name}: {x.results[m.fiscal_year].display} — {x.results[m.fiscal_year].reason}</li>)}</ul></details>}</td></tr>;
      })}</tbody>
    </Table>
  );
}

interface Snapshot {
  id: number; created_at: string; created_by: string; trigger: string; engine_version: string;
  input_changes: { fiscal_year: number | null; item: string; before: string; after: string; source_ref?: string; filing_date?: string; data_nature?: string; change_note?: string }[];
  output_changes: { key: string; name: string; fiscal_year: number | null; before: string; after: string; formula_version_before: string; formula_version_after: string | null }[];
}

function History({ id, basis }: { id: string; basis: string }) {
  const { data, error } = useApi<Snapshot[]>(`/companies/${id}/history?basis=${basis}`);
  if (!data) return <Loading error={error} />;
  return (
    <Card title="Change history of calculated results">
      <p className="muted">Each data change stores a snapshot of the outputs. Where an earlier result changed (for example after a restatement), both values and the source figures that moved are listed. Amounts here are in absolute units.</p>
      {data.length === 0 && <p>No snapshots yet.</p>}
      {data.map((s) => (
        <details key={s.id} className="snapshot">
          <summary><b>{when(s.created_at)}</b> · {s.trigger} · {s.output_changes.length} result(s) changed <span className="muted">by {s.created_by}</span></summary>
          {s.input_changes.length > 0 && <><h3>Source values updated</h3><Table compact>
            <thead><tr><th>Year</th><th>Item</th><th className="n">Before</th><th className="n">After</th><th>Source</th></tr></thead>
            <tbody>{s.input_changes.map((c, i) => <tr key={i}><td>{c.fiscal_year ? `FY${c.fiscal_year}` : "—"}</td><td>{c.item}</td><td className="n">{c.before}</td><td className="n">{c.after}</td>
              <td className="src">{[c.source_ref, c.data_nature, c.filing_date, c.change_note].filter(Boolean).join(" · ")}</td></tr>)}</tbody></Table></>}
          {s.output_changes.length > 0 && <><h3>Results that changed</h3><Table compact>
            <thead><tr><th>Metric</th><th>Year</th><th className="n">Before</th><th className="n">After</th><th>Formula version</th></tr></thead>
            <tbody>{s.output_changes.map((c) => <tr key={c.key}><td>{c.name}</td><td>{c.fiscal_year ? `FY${c.fiscal_year}` : "—"}</td><td className="n">{c.before}</td><td className="n">{c.after}</td>
              <td>{c.formula_version_before === c.formula_version_after ? c.formula_version_after : `${c.formula_version_before} → ${c.formula_version_after ?? "—"}`}</td></tr>)}</tbody></Table></>}
          {s.input_changes.length + s.output_changes.length === 0 && <p className="muted small">First snapshot, or only new results were added.</p>}
        </details>
      ))}
    </Card>
  );
}

export default function Analysis() {
  const { id = "" } = useParams();
  const s = useSelection(id);
  const [open, setOpen] = useState<Result>();
  const tab = s.params.get("tab") || "ratios";
  const c = s.company.data, a = s.analysis.data;
  if (!c) return <Loading error={s.company.error} />;
  const props = a && { a, fmt: s.fmt, onOpen: setOpen };
  return (
    <Page title="Financial Analysis" sub={<>{c.name} {c.is_sample && <SampleBadge />}</>}>
      <CompanyNav company={c} current="analysis" />
      <Controls s={s} />
      {!a || !props ? <Loading error={s.analysis.error} /> : <>
        {a.notices.map((n) => <Notice key={n} kind="warn">{n}</Notice>)}
        {a.industry_warning && <Notice kind="warn">{a.industry_warning}</Notice>}
        {a.gaps.length > 0 && <Notice kind="warn">No {a.basis} data for {a.gaps.map((y) => `FY${y}`).join(", ")}. The other basis is never substituted.</Notice>}
        {a.currencies.length > 1 && <Notice kind="warn">The selected years use different currencies ({a.currencies.join(", ")}). Cross-year calculations are N/A.</Notice>}
        <Tabs tabs={TABS} value={tab} onChange={(t) => s.set({ tab: t })} />
        {tab === "history" ? <History id={id} basis={a.basis} /> : a.years.length === 0 ? (
          <Card><p>No {a.basis} data for this selection. <Link to={`/statements/${id}`}>Manage statements</Link>.</p></Card>
        ) : <>
          {tab === "ratios" && <Ratios {...props} />}
          {tab === "trends" && <Trends {...props} />}
          {tab === "compare" && <Compare {...props} id={id} view={s.params.get("view")} />}
          {tab === "valuation" && <Valuation {...props} id={id} s={s} />}
          {tab === "scores" && <Scores {...props} />}
          {tab === "risks" && <Card title={`Risk indicators, ${title(a.basis).toLowerCase()} FY${a.years[0]}–FY${a.years.at(-1)}`}>
            <RiskList risks={a.risks} fmt={s.fmt} onOpen={setOpen} />
            {a.risks_not_evaluated.length > 0 && <details><summary>{a.risks_not_evaluated.length} rule check(s) could not be evaluated</summary>
              <ul className="small">{a.risks_not_evaluated.map((x, i) => <li key={i}>{x.rule_id}, {x.years.map((y) => `FY${y}`).join("/")}: {x.reason}</li>)}</ul></details>}
          </Card>}
          {tab === "missing" && <Card title="Missing data"><MissingData a={a} /></Card>}
        </>}
      </>}
      {open && <TraceDrawer result={open} fmt={s.fmt} onClose={() => setOpen(undefined)} />}
    </Page>
  );
}
