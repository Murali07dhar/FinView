import { groupNumbers, money, num, show, title, unitLabel, type MoneyFmt } from "../format";
import type { Input, Result } from "../types";
import { Badge, Modal, Notice, Table } from "./ui";

function inputValue(i: Input, f: MoneyFmt) {
  if (i.value === null) return title(i.status);
  if (i.status === "not_applicable") return "Not applicable (counted as nil)";
  if (i.unit === "currency") return money(i.value, { currency: i.currency, unit: f.unit });
  return num(i.value, i.currency, 6);
}

function sourceText(i: Input) {
  const s = i.source;
  if (s.market_data_id !== undefined) return `Market data dated ${s.as_of}: ${s.source_ref}${s.estimate_label ? ` — estimate: ${s.estimate_label}` : ""}`;
  return [`${s.source_ref}`, `version ${s.version_no} of ${s.version_count}`, s.data_nature,
    s.filing_date ? `filed ${s.filing_date}` : null, `${s.entry_method} entry by ${s.entered_by} on ${s.entered_at?.slice(0, 10)}`]
    .filter(Boolean).join(" · ");
}

export function TraceBody({ result: r, fmt }: { result: Result; fmt: MoneyFmt }) {
  const f = { currency: r.currency || fmt.currency, unit: fmt.unit };
  return (
    <div className="trace">
      <p className="expr">{r.expression}</p>
      <div className="trace-result">
        <strong>{show(r, f)}</strong>
        <span>{r.unit === "currency" ? unitLabel(f) : title(r.unit)}</span>
        {r.estimated && <Badge tone="est">Uses estimates</Badge>}
        {r.low_confidence && <Badge tone="est">Low confidence</Badge>}
      </div>
      {r.reason && <Notice kind="warn">{r.status === "nm" ? "Not meaningful" : "Not available"}: {r.reason}</Notice>}
      {r.warnings.map((w) => <Notice key={w} kind="warn">{w}</Notice>)}
      <dl className="facts">
        <dt>Formula ID</dt><dd>{r.formula_id} (version {r.formula_version})</dd>
        <dt>Financial year</dt><dd>{r.start_year ? `FY${r.start_year} to FY${r.fiscal_year}` : r.fiscal_year ? `FY${r.fiscal_year}` : "—"}</dd>
        <dt>Reporting basis</dt><dd>{title(r.basis)}</dd>
        {r.method && <><dt>Method used</dt><dd>{r.method}</dd></>}
        {r.variant && <><dt>Variant</dt><dd>{r.variant}</dd></>}
        {r.citation && <><dt>Published model</dt><dd>{r.citation}</dd></>}
      </dl>
      <h3>Inputs <small>({unitLabel(f)} for monetary values)</small></h3>
      {r.inputs.length === 0 ? <p className="muted">No inputs were resolved.</p> : (
        <Table compact>
          <thead><tr><th>Input</th><th>Year / role</th><th className="n">Value</th><th className="n">As recorded</th><th>Source</th></tr></thead>
          <tbody>
            {r.inputs.map((i, n) => (
              <tr key={n}>
                <td>{i.label}{i.status === "estimated" && <> <Badge tone="est">Estimate</Badge></>}</td>
                <td>{i.fiscal_year ? `FY${i.fiscal_year}` : "Market"}{i.role !== "current" && i.role !== "market" ? ` · ${i.role}` : ""}</td>
                <td className="n">{inputValue(i, f)}</td>
                <td className="n">{i.raw_value === null ? "—" : `${num(i.raw_value, i.currency, 6)} ${i.reporting_unit === "per share" ? "per share" : i.reporting_unit}`}</td>
                <td className="src">{sourceText(i)}{i.confirmation && <><br /><b>Confirmed by {i.confirmation.confirmed_by} on {i.confirmation.confirmed_at.slice(0, 10)}</b>{" "}({i.confirmation.kind === "none_issued" ? "none issued" : i.confirmation.kind})</>}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
      {r.steps.length > 0 && <>
        <h3>Intermediate steps <small>(absolute units)</small></h3>
        <Table compact>
          <tbody>
            {r.steps.map((s, n) => (
              <tr key={n}><td>{s.label}</td><td>{groupNumbers(s.expression, r.currency)}</td>
                <td className="n">= {s.unit === "currency" ? money(s.value, f) : num(s.value, r.currency, 4)}</td></tr>
            ))}
          </tbody>
        </Table>
      </>}
      {r.assumptions.length > 0 && <><h3>Assumptions</h3><ul>{r.assumptions.map((a) => <li key={a}>{a}</li>)}</ul></>}
    </div>
  );
}

export function TraceDrawer({ result, fmt, onClose }: { result: Result; fmt: MoneyFmt; onClose: () => void }) {
  return <Modal side title={`${result.name}${result.fiscal_year ? ` · FY${result.fiscal_year}` : ""}`} onClose={onClose}>
    <TraceBody result={result} fmt={fmt} />
  </Modal>;
}

/** A clickable result that opens its calculation trace. */
export function Value({ r, fmt, onOpen }: { r: Result; fmt: MoneyFmt; onOpen: (r: Result) => void }) {
  return (
    <button className={`value ${r.status !== "ok" ? "off" : ""}`} onClick={() => onOpen(r)}
      title={r.reason ?? (r.warnings.join("; ") || "Show calculation")}>
      {show(r, fmt)}
      {r.estimated && r.status === "ok" && <sup aria-label="estimated">e</sup>}
      {r.low_confidence && r.status === "ok" && <sup className="flag" aria-label="low confidence">?</sup>}
      {r.warnings.length > 0 && <sup className="flag" aria-label="has warnings">!</sup>}
    </button>
  );
}
