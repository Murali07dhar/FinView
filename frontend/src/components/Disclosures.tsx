import { money, title } from "../format";
import type { MoneyFmt } from "../format";
import type { Disclosures as D } from "../types";
import { Notice, Table } from "./ui";

const STATE: Record<string, string> = {
  reconciled: "Reconciled", unclassified_remainder: "Unclassified remainder",
  lines_exceed_total: "Captured lines exceed Current Liabilities", not_assessable: "Cannot be assessed",
};

/** Debt-like items as separate lines (never totalled, never in Total Debt) and the current-liabilities reconciliation. */
export function Disclosures({ d, years, fmt }: { d: D; years: number[]; fmt: MoneyFmt }) {
  if (!d || d.debt_like.length === 0 || years.length === 0) return null;
  const cell = (v?: { status: string; value: string | null }) =>
    !v ? "—" : v.value === null ? <span className="muted">{v.status === "missing" ? "Not recorded" : title(v.status)}</span> : money(v.value, fmt);
  const by = new Map(d.current_liabilities.map((r) => [r.fiscal_year, r]));
  const lineLabels = d.current_liabilities[0]?.lines.map((l) => l.label) ?? [];
  const amount = (raw: string | null | undefined) => (raw == null ? "—" : money(raw, fmt));
  return (
    <>
      <h3>Debt-like and customer-funded items <small>(not part of Total Debt)</small></h3>
      <p className="muted small">{d.debt_scope_note}</p>
      <Table compact>
        <thead><tr><th>Line item</th>{years.map((y) => <th key={y} className="n">FY{y}</th>)}</tr></thead>
        <tbody>{d.debt_like.map((r) => <tr key={r.key}><td>{r.label}</td>{years.map((y) => <td key={y} className="n">{cell(r.values[y])}</td>)}</tr>)}</tbody>
      </Table>
      <h3>Current liabilities reconciliation</h3>
      <p className="muted small">Reported Current Liabilities against the lines captured for it. A line that was not recorded is not counted as zero; what the captured lines do not explain is shown as the unclassified remainder.</p>
      <Table compact>
        <thead><tr><th>Item</th>{years.map((y) => <th key={y} className="n">FY{y}</th>)}</tr></thead>
        <tbody>
          <tr><td><b>Current Liabilities (reported)</b></td>{years.map((y) => <td key={y} className="n">{amount(by.get(y)?.current_liabilities)}</td>)}</tr>
          {lineLabels.map((label) => (
            <tr key={label}><td>&nbsp;&nbsp;{label}</td>{years.map((y) => {
              const l = by.get(y)?.lines.find((x) => x.label === label);
              if (!l) return <td key={y} className="n">—</td>;
              return <td key={y} className="n">{l.status === "included_elsewhere" ? <span className="muted">in borrowings</span>
                : l.value === null ? <span className="muted">Not recorded</span> : <>{money(l.value, fmt)}{l.status === "not_applicable" && " (nil)"}</>}</td>;
            })}</tr>
          ))}
          <tr><td>Captured lines, total</td>{years.map((y) => <td key={y} className="n">{amount(by.get(y)?.captured)}</td>)}</tr>
          <tr><td><b>Unclassified remainder</b></td>{years.map((y) => <td key={y} className="n">{amount(by.get(y)?.remainder)}</td>)}</tr>
          <tr><td>Result</td>{years.map((y) => <td key={y} className="n">{by.get(y) ? STATE[by.get(y)!.state] : "—"}</td>)}</tr>
        </tbody>
      </Table>
      {d.current_liabilities.flatMap((r) => r.notes.map((n) => <Notice key={`${r.fiscal_year}${n}`} kind="warn">FY{r.fiscal_year}: {n}</Notice>))}
    </>
  );
}
