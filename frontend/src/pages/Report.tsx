import { useState, type ReactNode } from "react";
import { useParams } from "react-router-dom";
import { useApi } from "../api";
import { Controls, useSelection } from "../components/AnalysisControls";
import { SeriesChart } from "../components/Charts";
import { RiskList } from "../components/RiskList";
import { TraceBody, TraceDrawer } from "../components/Trace";
import { Card, CompanyNav, Loading, Notice, Page, SampleBadge, Table } from "../components/ui";
import { money, num, title, unitLabel, yearHead } from "../format";
import type { ClassificationLists, Result } from "../types";
import { Disclosures } from "../components/Disclosures";
import { ScorePanels } from "../components/Scores";
import { MetricTable, MissingData } from "./Analysis";

const Section = ({ n, name, children }: { n: number; name: string; children: ReactNode }) =>
  <Card title={`${n}. ${name}`}>{children}</Card>;

export default function Report() {
  const { id = "" } = useParams();
  const s = useSelection(id);
  const [open, setOpen] = useState<Result>();
  const [traces, setTraces] = useState(false);
  const [preparedBy, setPreparedBy] = useState("");
  const [withEmail, setWithEmail] = useState(false);
  const { data: lists } = useApi<ClassificationLists>("/classification");
  const c = s.company.data, a = s.analysis.data;
  if (!c) return <Loading error={s.company.error} />;
  const fmt = s.fmt;
  const props = a && { a, fmt, onOpen: setOpen, charts: false };
  const table = (ids: string[] | string) => <MetricTable {...props!} metrics={a!.metrics.filter((m) => (Array.isArray(ids) ? ids.includes(m.id) : m.category === ids))} />;
  const all: Result[] = a ? [...a.metrics.flatMap((m) => a.years.map((y) => m.results[y])), ...a.growth, ...a.valuation, ...a.scores.flatMap((s) => Object.values(s.results))] : [];
  return (
    <Page title="Company Analysis Report" sub={<>{c.name} {c.is_sample && <SampleBadge />}</>}
      actions={<><button onClick={() => window.print()}>Print</button><a className="button primary" href={`/api/companies/${id}/report.pdf${s.qs}${(s.qs ? "&" : "?")}${new URLSearchParams({ ...(preparedBy.trim() ? { prepared_by: preparedBy.trim() } : {}), ...(withEmail ? { include_email: "true" } : {}) })}`}>Download PDF</a></>}>
      <CompanyNav company={c} current="reports" />
      <Controls s={s} />
      <div className="filters no-print">
        <label>Prepared by (optional)<input aria-label="Prepared by" maxLength={120} value={preparedBy} onChange={(e) => setPreparedBy(e.target.value)} placeholder="Name to print on the PDF" /></label>
        <label className="inline"><input type="checkbox" checked={withEmail} onChange={(e) => setWithEmail(e.target.checked)} /> Also print my email address on the PDF (off by default)</label>
      </div>
      {!a || !props ? <Loading error={s.analysis.error} /> : <div className="report">
        <p className="muted">Engine {a.engine_version} · {title(a.basis)} basis · {a.view === "latest" ? "latest saved versions" : "as originally reported"} · money in {a.currencies.length > 1 ? `${fmt.unit}, each year in its own currency` : unitLabel(fmt)} (the PDF uses the latest year's reporting unit). Decision support only; no investment recommendation.</p>
        {a.notices.map((n) => <Notice key={n} kind="warn">{n}</Notice>)}
        {a.industry_warning && <Notice kind="warn">{a.industry_warning}</Notice>}
        <Section n={1} name="Company profile">
          <dl className="facts"><dt>Name</dt><dd>{c.name}</dd><dt>Industry / sector</dt><dd>{c.industry} / {c.sector}</dd><dt>Country</dt><dd>{c.country}</dd>
            <dt>Sub-industry</dt><dd>{c.sub_industry || "—"}</dd>
            <dt>Listing</dt><dd>{[lists?.listing_statuses[c.listing_status], c.exchange, c.ticker].filter(Boolean).join(" / ") || "—"}</dd>
            <dt>Manufacturer</dt><dd>{lists?.manufacturer_flags[c.manufacturer_flag] ?? "Not stated"}</dd>
            <dt>Segment mix (share of revenue)</dt><dd>{c.segment_mix.length ? c.segment_mix.map((x) => `${x.name} ${x.share_percent}%`).join("; ") : "—"}</dd>
            <dt>Year-end (day/month)</dt><dd>{c.fye_day}/{c.fye_month}</dd></dl>
          {c.description && <><h3>Business description</h3><p>{c.description}</p></>}
        </Section>
        <Section n={2} name="Reporting basis and financial period">
          <Table compact><thead><tr><th>Year</th><th>Period end</th><th>Unit</th><th>Version</th><th>Nature</th><th>Source</th><th>Filed</th></tr></thead>
            <tbody>{a.periods.map((p) => <tr key={p.version_id}><td>FY{p.fiscal_year}</td><td>{p.period_end}</td><td>{p.currency} {p.unit}</td><td>{p.version_no} of {p.version_count}</td><td>{p.data_nature}</td><td>{p.source_ref}</td><td>{p.filing_date ?? "—"}</td></tr>)}</tbody></Table>
        </Section>
        {a.years.length === 0 ? <Card><p>No financial data for this selection.</p></Card> : <>
          <Section n={3} name="Financial statement summary">
            {[["balance_sheet", "Balance Sheet"], ["profit_loss", "Profit and Loss"], ["cash_flow", "Cash Flow"], ["opening", "Explicit opening balances"]].map(([key, label]) => {
              const rows = a.statements.filter((r) => r.statement === key);
              return rows.length === 0 ? null : <div key={key}><h3>{label}</h3><Table compact>
                <thead><tr><th>Line item</th>{a.years.map((y) => <th key={y} className="n">{yearHead(a, y)}</th>)}</tr></thead>
                <tbody>{rows.map((r) => <tr key={r.key}><td>{r.label}</td>{a.years.map((y) => {
                  const v = r.values[y];
                  return <td key={y} className="n">{v.value === null ? <span className="muted">{title(v.status)}</span> : r.kind === "money" ? money(v.value, fmt) : num(v.value, fmt.currency, 6)}{v.status === "estimated" && <sup>e</sup>}</td>;
                })}</tr>)}</tbody></Table></div>;
            })}
          </Section>
          <Section n={4} name="Historical revenue and profit trends">
            <SeriesChart analysis={a} fmt={fmt} kind="bar" title="Revenue and profit" ids={["D01", "D02", "D03", "D05"]} />
            {table(["D01", "D02", "D03", "D04", "D05", "D06", "D07", "D08"])}
          </Section>
          <Section n={5} name="Liquidity analysis">{table("liquidity")}</Section>
          <Section n={6} name="Profitability analysis">{table("profitability")}
            <h3>Earnings quality and cash conversion</h3>{table(["F8", "F9"])}
            <h3>Shares and payout</h3>{table("shareholder")}
            <h3>DuPont decomposition of return on equity</h3>
            <ScorePanels a={a} fmt={fmt} onOpen={setOpen} year={a.years.at(-1)!} kind="decomposition" /></Section>
          <Section n={7} name="Debt and solvency analysis">{table("leverage")}<Disclosures d={a.disclosures} years={a.years} fmt={fmt} /></Section>
          <Section n={8} name="Operational efficiency">{table("efficiency")}</Section>
          <Section n={9} name="Growth analysis">
            <Table><thead><tr><th>Metric</th><th>Period</th><th className="n">CAGR</th><th>Explanation</th></tr></thead>
              <tbody>{a.growth.map((r) => <tr key={r.formula_id}><td>{r.name}</td><td>FY{r.start_year}–FY{r.fiscal_year}</td><td className="n">{r.display}</td><td>{r.reason ?? r.warnings.join("; ")}</td></tr>)}</tbody></Table>
          </Section>
          <Section n={10} name="Cash flow analysis">{table(["D09", "D10", "FCF", "F63", "F64", "F65", "F66", "F67", "F68", "F69"])}</Section>
          <Section n={11} name="Basic valuation">
            <p>{a.market ? `Market data dated ${a.market.as_of} (${a.market.source}) with FY${a.valuation_year} financials.` : "No market data recorded."}
              {a.market?.expected_eps && ` ASSUMPTION: expected EPS ${a.market.expected_eps} (${a.market.expected_eps_label}) is an estimate.`}</p>
            <Table><thead><tr><th>Measure</th><th className="n">Result</th><th>Explanation</th></tr></thead>
              <tbody>{a.valuation.map((r) => <tr key={r.formula_id}><td>{r.name}</td><td className="n">{r.unit === "currency" && r.value ? `${money(r.value, { ...fmt, currency: r.currency })} (${r.currency} ${fmt.unit})` : r.display}</td><td>{r.reason ?? r.warnings.join("; ")}</td></tr>)}</tbody></Table>
          </Section>
        </>}
        <Section n={12} name="Risk indicators"><RiskList risks={a.risks} fmt={fmt} onOpen={setOpen} />
          {a.years.length > 0 && <><h3>Distress and earnings-quality scores</h3>
            <p className="muted small">Published models shown with the inputs behind them. No composite number, no verdict beyond Altman's own zone names, and none of them is a finding of distress or fraud.</p>
            <ScorePanels a={a} fmt={fmt} onOpen={setOpen} year={a.years.at(-1)!} kind="score" /></>}</Section>
        <Section n={13} name="Missing data"><MissingData a={a} /></Section>
        <Section n={14} name="Calculation assumptions"><ul>{a.assumptions.map((x) => <li key={x.text}>{x.text} <span className="muted small">({x.formulas.join(", ")})</span></li>)}</ul></Section>
        <Section n={15} name="Methodology limitations"><ul>{a.methodology_limitations.map((x) => <li key={x}>{x}</li>)}</ul>
          {c.sector_notes.trim() && <><h3>Sector caveat notes <small>(entered by the analyst)</small></h3>{c.sector_notes.trim().split("\n").filter((l) => l.trim()).map((l, i) => <p key={i}>{l.trim()}</p>)}</>}</Section>
        <Card title="Appendix: calculation traces">
          <p className="muted">Select any value above to inspect it. To include every trace in a browser printout, expand them first. The PDF always includes a trace appendix.</p>
          <button className="no-print" onClick={() => setTraces(!traces)}>{traces ? "Hide" : "Expand"} all {all.length} traces</button>
          {traces && all.map((r, i) => <div key={i} className="appendix"><h3>{r.formula_id} {r.name} — {r.start_year ? `FY${r.start_year}–` : ""}FY{r.fiscal_year}</h3><TraceBody result={r} fmt={fmt} /></div>)}
        </Card>
      </div>}
      {open && <TraceDrawer result={open} fmt={fmt} onClose={() => setOpen(undefined)} />}
    </Page>
  );
}
