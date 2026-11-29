import type { MoneyFmt } from "../format";
import type { Result, Risk } from "../types";
import { Value } from "./Trace";
import { Badge, Table } from "./ui";

export function RiskList({ risks, fmt, onOpen }: { risks: Risk[]; fmt: MoneyFmt; onOpen: (r: Result) => void }) {
  if (!risks.length) return <p className="muted">No rule was triggered on the available data. This does not mean there is no risk.</p>;
  return (
    <div className="risks">
      {risks.map((w) => (
        <article key={`${w.rule_id}-${w.years.join("-")}`} className="risk">
          <h3>{w.title} <Badge>{w.type === "condition" ? "Condition" : "Trend"}</Badge>{w.estimated && <> <Badge tone="est">Uses estimates</Badge></>}
            <span className="muted">{w.rule_id} · {w.years.map((y) => `FY${y}`).join(", ")}</span></h3>
          <p><b>Detected:</b> {w.detected}</p>
          <Table compact>
            <thead><tr><th>Figure</th>{w.years.map((y) => <th key={y} className="n">FY{y}</th>)}</tr></thead>
            <tbody>
              {[...new Set(w.figures.map((r) => r.formula_id))].map((id) => (
                <tr key={id}><td>{w.figures.find((r) => r.formula_id === id)!.name}</td>
                  {w.years.map((y) => {
                    const r = w.figures.find((x) => x.formula_id === id && x.fiscal_year === y);
                    return <td key={y} className="n">{r ? <Value r={r} fmt={fmt} onOpen={onOpen} /> : "—"}</td>;
                  })}</tr>
              ))}
            </tbody>
          </Table>
          <p><b>Why it may matter:</b> {w.why}</p>
          <p><b>Limitations:</b> {w.limitations}</p>
          <p className="src"><b>Source data:</b> {w.sources.map((s) => `FY${s.fiscal_year} v${s.version_no} — ${s.source_ref}`).join("; ")}</p>
        </article>
      ))}
    </div>
  );
}
