import { useState, type FormEvent } from "react";
import type { Api, User } from "../api";

export default function SignIn({ api, onSignedIn }: { api: Api; onSignedIn: (user: User) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      onSignedIn(await api.signIn(username, password));
    } catch (problem) {
      setError((problem as Error).message);
      setBusy(false);
    }
  }

  return (
    <main className="signin">
    <p className="brand">CreditMind<span> AI</span></p>
    <p className="hint">Explainable credit-risk decision support</p>
    <form className="card" onSubmit={submit}>
      <h1>Sign in</h1>
      <label>
        Name
        <input autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} autoFocus required />
      </label>
      <label>
        Password
        <input type="password" autoComplete="current-password" value={password}
          onChange={(e) => setPassword(e.target.value)} required />
      </label>
      {error && <p role="alert" className="error">{error}</p>}
      <button type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      <p className="hint">Forgotten your password? Ask your administrator to reset it.</p>
    </form>
    </main>
  );
}
