/** Display formatting only. All calculations happen in the backend engine. */
import type { Result } from "./types";

export const UNIT_SIZE: Record<string, number> = {
  absolute: 1, thousands: 1e3, lakhs: 1e5, millions: 1e6, crores: 1e7, billions: 1e9,
};
export interface MoneyFmt { currency: string; unit: string }

const locale = (currency: string) => (currency === "INR" ? "en-IN" : "en-US");

export function num(value: string | number, currency = "", max = 2, min = 0): string {
  const text = Number(value).toLocaleString(locale(currency), { maximumFractionDigits: max, minimumFractionDigits: min });
  return /^[-\u2212]0([.,]0+)?$/.test(text) ? text.slice(1) : text;      // never show negative zero
}
export function money(value: string | number, f: MoneyFmt): string {
  return num(Number(value) / UNIT_SIZE[f.unit], f.currency, 2, 2);
}
export const unitLabel = (f: MoneyFmt) => `${f.currency} ${f.unit === "absolute" ? "" : f.unit}`.trim();

export function show(r: Result, f: MoneyFmt): string {
  if (r.status !== "ok" || r.value === null) return r.display;
  return r.unit === "currency" ? money(r.value, { currency: r.currency || f.currency, unit: f.unit }) : r.display;
}
/** Column heading for a year; names the currency when the selected years differ. */
export const yearHead = (a: { currencies: string[]; periods: { fiscal_year?: number; currency: string }[] }, y: number) =>
  a.currencies.length > 1 ? `FY${y} (${a.periods.find((p) => p.fiscal_year === y)?.currency})` : `FY${y}`;
export const title = (s: string) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
export const when = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : "—";
export const groupNumbers = (expr: string, currency: string) =>
  expr.replace(/\d+(\.\d+)?/g, (m) => num(m, currency, 6));

export const CATEGORY_LABELS: Record<string, string> = {
  statement: "Statement figures", liquidity: "Liquidity", profitability: "Profitability", leverage: "Leverage",
  efficiency: "Operational efficiency", growth: "Growth", cashflow: "Cash flow", earnings_quality: "Earnings quality",
  shareholder: "Shares and payout", valuation: "Valuation",
};
