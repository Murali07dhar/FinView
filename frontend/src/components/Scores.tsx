import { useState } from "react";
import { Notice, Card, Table } from "./ui";
import { Value } from "./Trace";
import { money, num, type MoneyFmt } from "../format";
import type { Analysis, PiotroskiSignal, Result, ScoreComponent, ScoreResult, ScoreSet } from "../types";

type Open = (r: Result) => void;
const STATUS: Record<PiotroskiSignal["status"], string> = { pass: "Pass", fail: "Fail", not_evaluable: "Not evaluable" };

function componentValue(c: ScoreComponent) {
  if (c.value === null) return <span className="muted">N/A</span>;
  return <>{num(c.value, "", 4)}{c.unit === "percent" ? "%" : ""}</>;
}

function signalValues(s: PiotroskiSignal, fmt: MoneyFmt) {
  const one = (v: PiotroskiSignal["values"][number]) => v.value === null ? "—" : v.unit === "currency" ? money(v.value, fmt)
    : v.unit === "shares" ? num(v.value, fmt.currency, 0) : `${num(v.value, fmt.currency, 4)}${v.unit === "percent" ? "%" : ""}`;
  return s.values.map((v) => `${v.label}: ${one(v)}`).join(" · ");
}

/** One score or decomposition for one year: the number, the inputs behind it and what moved. No colour verdicts. */
function Detail({ s, r, onOpen, fmt }: { s: ScoreSet; r: ScoreResult; onOpen: Open; fmt: MoneyFmt }) {
  if (r.status !== "ok") {
    return <Notice kind={r.withheld ? "warn" : "info"}>{r.display}: {r.reason}</Notice>;
  }
  return (
    <div className="score-detail">
      <p className="score-figure"><strong>{r.display}</strong>
        {r.zone && <> — {r.zone.name} <span className="muted small">(Altman's published boundaries {r.zone.lower} and {r.zone.upper}; a value on a boundary is grey)</span></>}
        {" "}<button className="link" onClick={() => onOpen(r)}>Show calculation</button></p>
      {r.extreme_note && <p className="muted">{r.extreme_note}</p>}
      {r.cutoff && <p className="muted">Cutoff set by the owner: {r.cutoff.value}. The score is {r.cutoff.relation} it. {r.cutoff.note}</p>}
      {r.driver && <p><b>What moved:</b> {r.driver}</p>}
      {r.components.length > 0 && (
        <Table compact>
          <thead><tr><th>Component</th><th>Definition</th><th className="n">Value</th>{s.kind === "score" && <><th className="n">Weight</th><th className="n">Contribution</th></>}</tr></thead>
          <tbody>{r.components.map((c) => (
            <tr key={c.id}><td>{c.id} {c.label}{c.reason && <div className="small muted">{c.reason}</div>}</td><td className="muted">{c.formula}</td>
              <td className="n">{componentValue(c)}</td>
              {s.kind === "score" && <><td className="n">{c.weight ? num(c.weight, "", 3) : "—"}</td><td className="n">{c.contribution ? num(c.contribution, "", 4) : "—"}</td></>}</tr>
          ))}</tbody>
        </Table>
      )}
      {r.signals.length > 0 && (
        <Table compact>
          <thead><tr><th>Signal</th><th>Rule</th><th>Result</th><th>Inputs behind it</th></tr></thead>
          <tbody>{r.signals.map((x) => (
            <tr key={x.id}><td>{x.id} {x.name}</td><td className="muted">{x.rule}</td><td><b>{STATUS[x.status]}</b></td>
              <td className="small">{x.status === "not_evaluable" ? <span className="muted">{x.reason}</span> : <>{x.detail}<div className="muted">{signalValues(x, fmt)}</div></>}</td></tr>
          ))}</tbody>
        </Table>
      )}
      {r.reconciliation && <p className="muted small">Reconciliation: the factors multiply to net income {money(r.reconciliation.net_income, fmt)} ÷ average equity {money(r.reconciliation.average_equity, fmt)} ({fmt.currency} {fmt.unit}) = {num(r.reconciliation.roe_percent, "", 4)}% (residual {r.reconciliation.residual}). Average total assets and average equity are stored once per year and shared by every factor.</p>}
      {r.warnings.map((w) => <p key={w} className="small warn-text">{w}</p>)}
      <p className="muted small">Source and limits: {r.citation}</p>
    </div>
  );
}

export function ScorePanels({ a, fmt, onOpen, year, kind }: { a: Analysis; fmt: MoneyFmt; onOpen: Open; year: number; kind?: "score" | "decomposition" }) {
  return <>{a.scores.filter((s) => !kind || s.kind === kind).map((s) => {
    const r = s.results[year];
    return (
      <div key={s.id} className="score-panel">
        <h3>{s.name} <span className="muted small">{s.variant}</span></h3>
        <Table compact>
          <thead><tr><th>Year</th>{a.years.map((y) => <th key={y} className="n">FY{y}</th>)}</tr></thead>
          <tbody><tr><td>Result</td>{a.years.map((y) => <td key={y} className="n"><Value r={s.results[y]} fmt={fmt} onOpen={onOpen} />
            {s.results[y].zone && <div className="small muted">{s.results[y].zone!.name}</div>}</td>)}</tr></tbody>
        </Table>
        {r && <Detail s={s} r={r} onOpen={onOpen} fmt={fmt} />}
      </div>
    );
  })}</>;
}

export function Scores({ a, fmt, onOpen }: { a: Analysis; fmt: MoneyFmt; onOpen: Open }) {
  const [picked, setPicked] = useState(a.years.at(-1)!);
  const year = a.years.includes(picked) ? picked : a.years.at(-1)!;
  return (
    <Card title="Scores and DuPont analysis" extra={<label className="inline">Detail for <select aria-label="Year for score detail" value={year} onChange={(e) => setPicked(Number(e.target.value))}>
      {a.years.map((y) => <option key={y} value={y}>FY{y}</option>)}</select></label>}>
      <Notice kind="info">Published models shown with the inputs behind each number. There is no composite or blended score, no verdict colour, and none of these is a finding of distress or fraud. Altman zone names are the published ones; Piotroski is the raw count of signals; Beneish is the raw score until a cutoff is set.</Notice>
      <ScorePanels a={a} fmt={fmt} onOpen={onOpen} year={year} />
    </Card>
  );
}
