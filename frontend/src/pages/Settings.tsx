import { useState } from "react";
import { api, useApi } from "../api";
import { Card, Field, Loading, Notice, Page, Table, useAppContext } from "../components/ui";
import { when } from "../format";
import { CATEGORY_LABELS } from "../format";
import type { User } from "../types";

function Password() {
  const [current_password, setCurrent] = useState("");
  const [new_password, setNew] = useState("");
  const [message, setMessage] = useState<{ ok: boolean; text: string }>();
  return (
    <Card title="Change password">
      <form className="form-grid" onSubmit={(e) => {
        e.preventDefault();
        api("/auth/password", "POST", { current_password, new_password }).then(
          () => { setMessage({ ok: true, text: "Password changed. Other sessions were signed out." }); setCurrent(""); setNew(""); },
          (x: Error) => setMessage({ ok: false, text: x.message }));
      }}>
        <Field label="Current password"><input type="password" required autoComplete="current-password" value={current_password} onChange={(e) => setCurrent(e.target.value)} /></Field>
        <Field label="New password (10+ characters)"><input type="password" required minLength={10} autoComplete="new-password" value={new_password} onChange={(e) => setNew(e.target.value)} /></Field>
        <div className="row bottom"><button className="primary">Change password</button></div>
      </form>
      {message && <Notice kind={message.ok ? "ok" : "error"}>{message.text}</Notice>}
    </Card>
  );
}

function Users() {
  const { user } = useAppContext();
  const { data, error, reload } = useApi<User[]>("/users");
  const [form, setForm] = useState({ email: "", name: "", role: "analyst", password: "" });
  const [message, setMessage] = useState("");
  const run = (p: Promise<unknown>) => p.then(() => { setMessage(""); reload(); }, (e: Error) => setMessage(e.message));
  return (
    <Card title="Users">
      {!data ? <Loading error={error} /> : (
        <Table>
          <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th></tr></thead>
          <tbody>{data.map((u) => (
            <tr key={u.id}><td>{u.name}</td><td>{u.email}</td>
              <td><select aria-label={`Role of ${u.email}`} value={u.role} disabled={u.id === user.id} onChange={(e) => run(api(`/users/${u.id}`, "PATCH", { role: e.target.value }))}>
                <option>viewer</option><option>analyst</option><option>admin</option></select></td>
              <td>{u.is_active ? "Active" : "Disabled"} {u.id !== user.id && <button className="link" onClick={() => run(api(`/users/${u.id}`, "PATCH", { is_active: !u.is_active }))}>{u.is_active ? "Disable" : "Enable"}</button>}</td></tr>
          ))}</tbody>
        </Table>
      )}
      <h3>Add user</h3>
      <form className="form-grid" onSubmit={(e) => { e.preventDefault(); run(api("/users", "POST", form).then(() => setForm({ email: "", name: "", role: "analyst", password: "" }))); }}>
        <Field label="Name"><input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
        <Field label="Email"><input type="email" required autoComplete="off" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
        <Field label="Role"><select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}><option>viewer</option><option>analyst</option><option>admin</option></select></Field>
        <Field label="Initial password (10+ characters)"><input type="password" required minLength={10} autoComplete="new-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
        <div className="row bottom"><button className="primary">Create user</button></div>
      </form>
      {message && <Notice kind="error">{message}</Notice>}
    </Card>
  );
}

interface AuditRow { id: number; at: string; user: string; role: string; action: string; company: string; detail: string;
  changes: { field: string; old: string | null; new: string | null }[] }
interface Integrity { ok: boolean; problems: { kind: string; id: number; message: string }[]; audit_entries: number;
  versions: number; snapshots: number; audit_head_hash: string }

function AuditAndIntegrity() {
  const { data, error } = useApi<AuditRow[]>("/audit?limit=100");
  const [result, setResult] = useState<Integrity>();
  const [failure, setFailure] = useState("");
  return (
    <Card title="Audit log and integrity" extra={<button onClick={() => api<Integrity>("/integrity").then((r) => { setResult(r); setFailure(""); }, (e: Error) => setFailure(e.message))}>Verify integrity</button>}>
      <p className="muted">Every entry records who did what and when, with old and new values where they apply. Entries are chained
        by hash, and each saved financial year and analysis snapshot has a content hash, so later changes can be detected. Passwords and
        session tokens are never recorded.</p>
      {failure && <Notice kind="error">{failure}</Notice>}
      {result && (result.ok
        ? <Notice kind="ok">Integrity check passed: {result.audit_entries} audit entries, {result.versions} financial-year versions and {result.snapshots} snapshots match their hashes.
            Audit chain head <code>{result.audit_head_hash.slice(0, 16)}…</code>. Keep a copy of the full value outside this computer to detect removal of the newest entries: <code>{result.audit_head_hash}</code></Notice>
        : <Notice kind="error">{result.problems.length} problem(s) found: {result.problems.slice(0, 5).map((p) => `${p.kind} ${p.id}: ${p.message}`).join("; ")}</Notice>)}
      {!data ? <Loading error={error} /> : (
        <Table compact>
          <thead><tr><th>When</th><th>Who</th><th>Action</th><th>Company</th><th>Detail</th><th>Changes</th></tr></thead>
          <tbody>{data.map((a) => (
            <tr key={a.id}><td className="nowrap">{when(a.at)}</td><td>{a.user}{a.role && <span className="muted"> ({a.role})</span>}</td><td>{a.action}</td>
              <td>{a.company}</td><td>{a.detail}</td>
              <td className="muted">{a.changes.map((c) => `${c.field}: ${c.old ?? "—"} → ${c.new ?? "—"}`).join("; ")}</td></tr>
          ))}</tbody>
        </Table>
      )}
    </Card>
  );
}

export default function Settings() {
  const { user, meta } = useAppContext();
  return (
    <Page title="Settings">
      <Password />
      {user.role === "admin" && <Users />}
      {user.role === "admin" && <AuditAndIntegrity />}
      <Card title="Formula reference" extra={<span className="muted">{meta.formulas.length} definitions</span>}>
        <p className="muted">Analysis settings that differ by company (EPS basis, risk-rule choices) are on each company's edit page.</p>
        <Table compact>
          <thead><tr><th>ID</th><th>Name</th><th>Group</th><th>Definition</th><th>Edge cases</th><th>Version</th></tr></thead>
          <tbody>{meta.formulas.map((f) => (
            <tr key={f.id}><td>{f.id}</td><td>{f.name}</td><td>{CATEGORY_LABELS[f.category]}</td><td>{f.expression}</td><td className="muted">{f.edge_cases}</td><td>{f.version}</td></tr>
          ))}</tbody>
        </Table>
      </Card>
    </Page>
  );
}
