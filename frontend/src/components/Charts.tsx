import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { money, num, UNIT_SIZE, unitLabel, yearHead, type MoneyFmt } from "../format";
import type { Analysis } from "../types";
import { Card, Table } from "./ui";

// Fixed categorical order (validated for colour-vision deficiency); colour follows the series.
const SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"];
const INK = "#5b6475";

export function SeriesChart({ analysis, ids, title, kind, fmt }: {
  analysis: Analysis; ids: string[]; title: string; kind: "bar" | "line"; fmt: MoneyFmt;
}) {
  const metrics = ids.map((id) => analysis.metrics.find((m) => m.id === id)!).filter(Boolean);
  const unit = metrics[0]?.unit;
  const isMoney = unit === "currency";
  const f = { currency: analysis.currencies[analysis.currencies.length - 1] ?? fmt.currency, unit: fmt.unit };
  if (isMoney && analysis.currencies.length > 1)
    return <Card title={title}><p className="muted">Not charted: the selected years use different currencies.</p></Card>;
  // Unavailable results stay null: a gap in the chart, never a zero.
  const rows = analysis.years.map((y) => {
    const row: Record<string, number | string | null> = { year: `FY${y}` };
    metrics.forEach((m) => {
      const r = m.results[y];
      row[m.id] = r.value === null ? null : isMoney ? Number(r.value) / UNIT_SIZE[fmt.unit] : Number(r.value);
    });
    return row;
  });
  const suffix = unit === "percent" ? "%" : unit === "multiple" ? "x" : unit === "days" ? " days" : "";
  const label = (v: number) => `${num(v, f.currency, 2)}${suffix}`;
  const common = (
    <>
      <CartesianGrid vertical={false} stroke="#e6e9ef" />
      <XAxis dataKey="year" tick={{ fill: INK, fontSize: 12 }} tickLine={false} axisLine={{ stroke: "#c9ced8" }} />
      <YAxis tick={{ fill: INK, fontSize: 12 }} tickLine={false} axisLine={false} width={72}
        tickFormatter={(v: number) => `${num(v, f.currency, 2)}${unit === "percent" ? "%" : ""}`} />
      <Tooltip formatter={(v: number, name: string) => [label(v), name]} cursor={{ fill: "#14213d0a" }} />
      {metrics.length > 1 && <Legend iconType="square" formatter={(v: string) => <span style={{ color: INK }}>{v}</span>} />}
      <ReferenceLine y={0} stroke="#9aa2b1" />
    </>
  );
  return (
    <Card title={title} extra={<span className="muted">{isMoney ? unitLabel(f) : suffix.trim()}</span>}>
      <div className="chart" role="img" aria-label={`${title}; values are listed in the data table below`}>
        <ResponsiveContainer width="100%" height={260}>
          {kind === "bar" ? (
            <BarChart data={rows} barGap={2} margin={{ top: 6, right: 8 }}>
              {common}
              {metrics.map((m, i) => <Bar key={m.id} dataKey={m.id} name={m.name} fill={SERIES[i]} maxBarSize={26} radius={[3, 3, 0, 0]} isAnimationActive={false} />)}
            </BarChart>
          ) : (
            <LineChart data={rows} margin={{ top: 6, right: 8 }}>
              {common}
              {metrics.map((m, i) => <Line key={m.id} dataKey={m.id} name={m.name} stroke={SERIES[i]} strokeWidth={2} dot={{ r: 4 }} connectNulls={false} isAnimationActive={false} />)}
            </LineChart>
          )}
        </ResponsiveContainer>
      </div>
      <details className="no-print">
        <summary>Data table</summary>
        <Table compact>
          <thead><tr><th>Metric</th>{analysis.years.map((y) => <th key={y} className="n">{yearHead(analysis, y)}</th>)}</tr></thead>
          <tbody>
            {metrics.map((m) => (
              <tr key={m.id}><td>{m.name}</td>{analysis.years.map((y) => {
                const r = m.results[y];
                return <td key={y} className="n">{r.value === null ? r.display : isMoney ? money(r.value, { ...f, currency: r.currency }) : r.display}</td>;
              })}</tr>
            ))}
          </tbody>
        </Table>
      </details>
    </Card>
  );
}
