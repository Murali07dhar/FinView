import { cloneElement, createContext, useContext, useEffect, useId, useState, type ReactElement, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useApi } from "../api";
import type { Company, Meta, User } from "../types";

export const AppContext = createContext<{ user: User; meta: Meta }>(null!);
export const useAppContext = () => useContext(AppContext);
export const useCanEdit = () => useAppContext().user.role !== "viewer";
export const useIsAdmin = () => useAppContext().user.role === "admin";

export function Page({ title, sub, actions, children }: { title: string; sub?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  useEffect(() => { document.title = `${title} — FinLens`; }, [title]);
  return (
    <>
      <header className="page-head">
        <div><h1>{title}</h1>{sub && <div className="sub">{sub}</div>}</div>
        {actions && <div className="actions no-print">{actions}</div>}
      </header>
      {children}
    </>
  );
}

export function Card({ title, extra, children }: { title?: ReactNode; extra?: ReactNode; children: ReactNode }) {
  return (
    <section className="card">
      {(title || extra) && <div className="card-head">{title && <h2>{title}</h2>}{extra}</div>}
      {children}
    </section>
  );
}

export const Table = ({ children, compact }: { children: ReactNode; compact?: boolean }) => (
  <div className="table-wrap"><table className={compact ? "compact" : ""}>{children}</table></div>
);

export function Notice({ kind = "info", children }: { kind?: "info" | "warn" | "error" | "ok"; children: ReactNode }) {
  return <div className={`notice ${kind}`} role={kind === "error" ? "alert" : "status"}>{children}</div>;
}

export function Loading({ error }: { error?: string }) {
  return error ? <Notice kind="error">{error}</Notice> : <p className="muted">Loading…</p>;
}

export const Badge = ({ children, tone = "" }: { children: ReactNode; tone?: string }) => <span className={`badge ${tone}`}>{children}</span>;
export const SampleBadge = () => <Badge tone="sample">Fictional sample</Badge>;

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: [T, string][]; value: T; onChange: (t: T) => void }) {
  return (
    <div className="tabs no-print" role="tablist">
      {tabs.map(([key, label]) => (
        <button key={key} role="tab" aria-selected={key === value} className={key === value ? "on" : ""}
          onClick={() => onChange(key)}>{label}</button>
      ))}
    </div>
  );
}

export function Field({ label, hint, error, children }: { label: string; hint?: string; error?: string; children: ReactElement }) {
  const id = useId();
  const described = [hint && `${id}-h`, error && `${id}-e`].filter(Boolean).join(" ") || undefined;
  return (
    <div className={`field ${error ? "bad" : ""}`}>
      <label htmlFor={id}><span>{label}</span></label>
      {cloneElement(children, { id, "aria-describedby": described, "aria-invalid": error ? true : undefined })}
      {hint && <small id={`${id}-h`}>{hint}</small>}
      {error && <small id={`${id}-e`} className="error-text">{error}</small>}
    </div>
  );
}

export function Modal({ title, onClose, children, side }: { title: string; onClose: () => void; children: ReactNode; side?: boolean }) {
  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [onClose]);
  return (
    <div className={`overlay ${side ? "side" : ""} no-print`} onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={title}>
        <div className="card-head"><h2>{title}</h2><button className="ghost" onClick={onClose} autoFocus>Close</button></div>
        {children}
      </div>
    </div>
  );
}

export function ConfirmDelete({ title, expected, warning, onConfirm, onClose, action = "Delete permanently" }: {
  title: string; expected: string; warning: string; onConfirm: () => Promise<void>; onClose: () => void; action?: string;
}) {
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Modal title={title} onClose={onClose}>
      <p>{warning}</p>
      <Field label={`Type "${expected}" to confirm`}><input value={text} onChange={(e) => setText(e.target.value)} /></Field>
      {error && <Notice kind="error">{error}</Notice>}
      <div className="row end">
        <button className="ghost" onClick={onClose}>Cancel</button>
        <button className="danger" disabled={text !== expected || busy}
          onClick={() => { setBusy(true); onConfirm().catch((e: Error) => { setError(e.message); setBusy(false); }); }}>
          {action}
        </button>
      </div>
    </Modal>
  );
}

/** Shared "choose a company first" screen for the section pages. */
export function CompanyPicker({ section, title }: { section: string; title: string }) {
  const { data, error } = useApi<{ companies: Company[] }>("/companies");
  const navigate = useNavigate();
  return (
    <Page title={title} sub="Choose a company">
      {!data ? <Loading error={error} /> : data.companies.length === 0 ? (
        <Card><p>No companies yet. <Link to="/companies/new">Add a company</Link> first.</p></Card>
      ) : (
        <Card>
          <Table>
            <thead><tr><th>Company</th><th>Sector</th><th>Consolidated years</th><th>Standalone years</th></tr></thead>
            <tbody>
              {data.companies.map((c) => (
                <tr key={c.id} className="click" onClick={() => navigate(`/${section}/${c.id}`)}>
                  <td><Link to={`/${section}/${c.id}`}>{c.name}</Link> {c.is_sample && <SampleBadge />}</td>
                  <td>{c.sector}</td>
                  <td>{c.years.consolidated.map((y) => `FY${y}`).join(", ") || "—"}</td>
                  <td>{c.years.standalone.map((y) => `FY${y}`).join(", ") || "—"}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
      )}
    </Page>
  );
}

export function CompanyNav({ company, current }: { company: Company; current: "overview" | "statements" | "analysis" | "reports" }) {
  const items = [["overview", `/companies/${company.id}`, "Overview"], ["statements", `/statements/${company.id}`, "Financial statements"],
    ["analysis", `/analysis/${company.id}`, "Analysis"], ["reports", `/reports/${company.id}`, "Report"]];
  return (
    <nav className="subnav no-print">
      {items.map(([k, to, label]) => <Link key={k} to={to} className={k === current ? "on" : ""}>{label}</Link>)}
    </nav>
  );
}
