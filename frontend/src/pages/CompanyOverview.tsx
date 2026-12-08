import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useApi } from "../api";
import { SeriesChart } from "../components/Charts";
import { RiskList } from "../components/RiskList";
import { TraceDrawer, Value } from "../components/Trace";
import { Card, CompanyNav, Loading, Notice, Page, SampleBadge, Table, useCanEdit } from "../components/ui";
import { title, unitLabel, yearHead } from "../format";
import type { Analysis, Company, Result } from "../types";

const KEY_METRICS = ["D01", "D05", "FCF", "F3", "F12", "F14", "F16", "F17", "F22", "F25", "F29", "F34"];

export default function CompanyOverview() {
  const { id } = useParams();
  const company = useApi<Company>(`/companies/${id}`);
  const analysis = useApi<Analysis>(`/companies/${id}/analysis`);
  const [open, setOpen] = useState<Result>();
  const canEdit = useCanEdit();
  const c = company.data, a = analysis.data;
  if (!c) return <Loading error={company.error} />;
  const fmt = { currency: a?.currencies.at(-1) ?? c.currency, unit: a?.display_unit ?? "absolute" };
  const shown = a?.years.slice(-3) ?? [];
  const latestRisks = a?.risks.filter((r) => r.years.includes(a.years[a.years.length - 1])) ?? [];
  return (
    <Page title={c.name} sub={<>{c.industry} · {c.sector} · {c.country} {c.is_sample && <SampleBadge />}</>}
      actions={canEdit && <Link className="button" to={`/companies/${c.id}/edit`}>Edit company</Link>}>
      <CompanyNav company={c} current="overview" />
      {c.classification_hint && <Notice kind="warn">{c.classification_hint}</Notice>}
      <Card title="Company details">
        <dl className="facts">
          <dt>Sub-industry</dt><dd>{c.sub_industry || "—"}</dd><dt>Listing</dt><dd>{[c.listing_status, c.exchange].filter(Boolean).join(" / ") || "—"}</dd>
          <dt>Ticker</dt><dd>{c.ticker || "—"}</dd><dt>Currency</dt><dd>{c.currency}</dd>
          <dt>Year-end (day/month)</dt><dd>{c.fye_day}/{c.fye_month}</dd><dt>Preferred basis</dt><dd>{title(c.reporting_basis)}</dd>
          <dt>Consolidated years</dt><dd>{c.years.consolidated.map((y) => `FY${y}`).join(", ") || "None"}</dd>
          <dt>Standalone years</dt><dd>{c.years.standalone.map((y) => `FY${y}`).join(", ") || "None"}</dd>
        </dl>
        {c.description && <p>{c.description}</p>}
      </Card>
      {!a ? <Loading error={analysis.error} /> : a.years.length === 0 ? (
        <Card><p>No {c.reporting_basis} financial data yet. <Link to={`/statements/${c.id}`}>Enter or import statements</Link>.</p></Card>
      ) : <>
        {a.industry_warning && <Notice kind="warn">{a.industry_warning}</Notice>}
        {a.gaps.length > 0 && <Notice kind="warn">No {a.basis} data for {a.gaps.map((y) => `FY${y}`).join(", ")}.</Notice>}
        <div className="grid two">
          <SeriesChart analysis={a} fmt={fmt} kind="bar" title="Revenue and profit" ids={["D01", "D02", "D03", "D05"]} />
          <SeriesChart analysis={a} fmt={fmt} kind="line" title="Margins" ids={["F11", "F12", "F14"]} />
        </div>
        <Card title="Key figures" extra={<span className="muted">{title(a.basis)} · {unitLabel(fmt)} · select a value to see its calculation</span>}>
          <Table>
            <thead><tr><th>Metric</th>{shown.map((y) => <th key={y} className="n">{yearHead(a, y)}</th>)}</tr></thead>
            <tbody>{KEY_METRICS.map((fid) => {
              const m = a.metrics.find((x) => x.id === fid)!;
              return <tr key={fid}><td>{m.name}</td>{shown.map((y) => <td key={y} className="n"><Value r={m.results[y]} fmt={fmt} onOpen={setOpen} /></td>)}</tr>;
            })}</tbody>
          </Table>
          <p className="small muted"><sup>e</sup> uses estimates · <sup className="flag">!</sup> has warnings · <Link to={`/analysis/${c.id}`}>All ratios and trends</Link></p>
        </Card>
        <Card title={`Risk warnings involving FY${a.years.at(-1)}`} extra={<Link to={`/analysis/${c.id}?tab=risks`}>All {a.risks.length} warnings</Link>}>
          <RiskList risks={latestRisks} fmt={fmt} onOpen={setOpen} />
        </Card>
      </>}
      {open && <TraceDrawer result={open} fmt={fmt} onClose={() => setOpen(undefined)} />}
    </Page>
  );
}
