import { useState } from "react";
import { api } from "../api";
import { Field, Notice } from "../components/ui";
import type { User } from "../types";

export default function Login({ onSignedIn }: { onSignedIn: (u: User) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <div className="login">
      <form className="card" onSubmit={(e) => {
        e.preventDefault(); setBusy(true); setError("");
        api<User>("/auth/login", "POST", { email, password }).then(onSignedIn, (x: Error) => { setError(x.message); setBusy(false); });
      }}>
        <h1>FinLens</h1>
        <p className="muted">Sign in to the financial analysis platform.</p>
        <Field label="Email"><input type="email" required autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} autoFocus /></Field>
        <Field label="Password"><input type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        {error && <Notice kind="error">{error}</Notice>}
        <button className="primary" disabled={busy}>Sign in</button>
        <p className="muted small">Accounts are created by an administrator.</p>
      </form>
    </div>
  );
}
