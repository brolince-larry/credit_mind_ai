import { useState, type ChangeEvent, type FormEvent } from "react";
import type { Application } from "../api";
import { buildApplication, FIELDS, GROUPS, shown } from "../form";

export default function ApplicationForm({ onSubmit }: { onSubmit: (a: Application) => Promise<void> }) {
  const [loaded, setLoaded] = useState<Application>({});
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const filled = Object.values(loaded).filter((v) => v !== null).length;

  async function load(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    try {
      const data = JSON.parse(await file.text());
      if (!data || typeof data !== "object" || Array.isArray(data)) throw new Error();
      setLoaded(data as Application);
      setEdits({});
      setError("");
    } catch {
      setError("That file is not an application in JSON format.");
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await onSubmit(buildApplication(loaded, edits));
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate>
      <div className="page-head"><h1>New assessment</h1></div>
      <section className="card">
        <label className="file">
          Load a full application (JSON file)
          <input type="file" accept="application/json,.json" onChange={load} />
        </label>
        <p className="hint">
          {filled
            ? `${filled} values loaded. The fields below are the main ones; the rest are sent as loaded.`
            : "Or type the main values. A score from these alone is much less reliable."}
        </p>
      </section>
      {GROUPS.map((group) => (
        <fieldset key={group} className="card">
          <legend>{group}</legend>
          <div className="grid">
            {FIELDS.filter((field) => field.group === group).map((field) => (
              <label key={field.name}>
                {field.label}{field.required && " *"}
                <input
                  inputMode="decimal"
                  value={shown(field, loaded, edits)}
                  onChange={(e) => setEdits({ ...edits, [field.name]: e.target.value })}
                />
              </label>
            ))}
          </div>
        </fieldset>
      ))}
      <p className="hint">* required</p>
      {error && <p role="alert" className="error">{error}</p>}
      <button type="submit" className="primary" disabled={busy}>{busy ? "Assessing…" : "Assess application"}</button>
      <button type="button" onClick={() => { setLoaded({}); setEdits({}); setError(""); }}>Clear</button>
    </form>
  );
}
