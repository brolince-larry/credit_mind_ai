import { useState, type FormEvent } from "react";
import { createApi, type Api } from "../api";

export default function SignIn({ onSignedIn }: { onSignedIn: (api: Api) => void }) {
  const [key, setKey] = useState("");
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    const api = createApi(key);
    try {
      await api.checkKey();
      onSignedIn(api);
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  return (
    <form className="card narrow" onSubmit={submit}>
      <h2>Sign in</h2>
      <label>
        Your API key
        <input type="password" value={key} onChange={(e) => setKey(e.target.value)} autoFocus required />
      </label>
      {error && <p role="alert" className="error">{error}</p>}
      <button type="submit">Sign in</button>
    </form>
  );
}
