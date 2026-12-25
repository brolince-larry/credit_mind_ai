import { useState, type ChangeEvent, type FormEvent } from "react";
import type { Application } from "../api";
import { buildApplication, FIELDS, shown } from "../form";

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
    <form className="card" onSubmit={submit} noValidate>
      <h2>New assessment</h2>
      <label className="file">
        Load a full application (JSON file)
        <input type="file" accept="application/json,.json" onChange={load} />
      </label>
      <p className="hint">
        {filled
          ? `${filled} values loaded. The fields below are the main ones; the rest are sent as loaded.`
          : "Or type the main values. A score from these alone is much less reliable."}
      </p>
      <div className="grid">
        {FIELDS.map((field) => (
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
      {error && <p role="alert" className="error">{error}</p>}
      <button type="submit" disabled={busy}>{busy ? "Assessing…" : "Assess application"}</button>
      <button type="button" className="secondary" onClick={() => { setLoaded({}); setEdits({}); setError(""); }}>
        Clear
      </button>
    </form>
  );
}
