import { useState, type FormEvent } from "react";
import { ApiError, type Api, type User } from "../api";
import Icon, { Brand } from "./Icon";

export default function SignIn({ api, onSignedIn }: { api: Api; onSignedIn: (user: User) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [needsCode, setNeedsCode] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      onSignedIn(await api.signIn(username, password, needsCode ? code.trim() : undefined));
    } catch (problem) {
      if (problem instanceof ApiError && problem.codeRequired) setNeedsCode(true);
      else setError((problem as Error).message);
      setBusy(false);
    }
  }

  return (
    <main className="signin">
    <section className="pitch">
      <Brand />
      <h2>Lending decisions you can explain.</h2>
      <ul>
        {["Risk scores with the reasons behind them", "Offers, repayments and arrears in one place", "Every action recorded under a name"]
          .map((text) => <li key={text}><Icon name="check" />{text}</li>)}
      </ul>
    </section>
    <div className="panel">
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
      {needsCode && (
        <label>
          Code from your authenticator app
          <input autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} autoFocus required />
          <span className="hint">Lost your phone? Enter one of your recovery codes.</span>
        </label>
      )}
      {error && <p role="alert" className="error">{error}</p>}
      <button type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      <p className="hint">Forgotten your password? Ask your administrator to reset it.</p>
    </form>
    </div>
    </main>
  );
}
