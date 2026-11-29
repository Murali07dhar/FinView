import { useState } from "react";
import { api, useApi } from "../api";
import { Card, Field, Loading, Notice, Page, Table, useAppContext } from "../components/ui";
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

export default function Settings() {
  const { user, meta } = useAppContext();
  return (
    <Page title="Settings">
      <Password />
      {user.role === "admin" && <Users />}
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
