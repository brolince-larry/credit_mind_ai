import { useState, type FormEvent } from "react";
import type { Api, Identity as Record_, IdentityCheck } from "../api";
import { when } from "../format";

const STATUS = {
  verified: ["enabled", "ID verified"], rejected: ["disabled", "ID check failed"],
  name_changed: ["needs_review", "Name changed since the check"], not_checked: ["needs_review", "ID not checked"],
} as const;
const DOCUMENT = { national_id: "National ID", passport: "Passport" };
const EMPTY: IdentityCheck = { outcome: "verified", document: "national_id", number: "", seen_in_person: false, note: "" };

interface Props { api: Api; id: string; identity: Record_; canCheck: boolean; hasDetails: boolean; onSaved: () => Promise<void> }

export default function Identity({ api, id, identity, canCheck, hasDetails, onSaved }: Props) {
  const [form, setForm] = useState<IdentityCheck>(EMPTY);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [tone, text] = STATUS[identity.status];
  const { check, phone_confirmed: phone } = identity;

  async function save(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api.checkIdentity(id, form);
      setForm(EMPTY);
      await onSaved();
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <div className="toolbar"><h2>Identity</h2><span className={`status ${tone}`}>{text}</span></div>
      <dl className="counts">
        <dt>Document seen</dt>
        <dd>{check ? `${DOCUMENT[check.document]} ending ${check.number_last4}` : "None"}</dd>
        {check && <><dt>Checked by</dt><dd>{check.checked_by}, {when(check.created_at)}</dd></>}
        {check?.note && <><dt>Note</dt><dd>{check.note}</dd></>}
        <dt>Phone</dt>
        <dd>{phone ? `Confirmed by one-time code${phone.simulated ? " (simulator only)" : ""}` : "Not confirmed"}</dd>
      </dl>
      {canCheck && !hasDetails && <p className="hint">Record a name and phone before checking the ID.</p>}
      {canCheck && hasDetails && (
        <details>
          <summary>{check ? "Check again" : "Record an ID check"}</summary>
          <form onSubmit={save} className="grid">
            <label>Document
              <select value={form.document} onChange={(e) => setForm({ ...form, document: e.target.value as IdentityCheck["document"] })}>
                <option value="national_id">National ID</option><option value="passport">Passport</option>
              </select>
            </label>
            <label>Document number<input required minLength={5} maxLength={20} autoComplete="off" value={form.number} onChange={(e) => setForm({ ...form, number: e.target.value })} /></label>
            <label>Result
              <select value={form.outcome} onChange={(e) => setForm({ ...form, outcome: e.target.value as IdentityCheck["outcome"] })}>
                <option value="verified">Verified</option><option value="rejected">Failed</option>
              </select>
            </label>
            <label>{form.outcome === "rejected" ? "Why it failed" : "Note (optional)"}<input maxLength={500} required={form.outcome === "rejected"} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} /></label>
            {form.outcome === "verified" && (
              <label className="choice"><input type="checkbox" required checked={form.seen_in_person} onChange={(e) => setForm({ ...form, seen_in_person: e.target.checked })} /> I saw the original document and compared its photo with the person</label>
            )}
            <div><button type="submit" className="primary" disabled={busy}>Save check</button></div>
          </form>
          <p className="hint">The full number is not stored: only its last four characters and a scrambled code that spots duplicates. No photo is kept.</p>
          {error && <p role="alert" className="error">{error}</p>}
        </details>
      )}
    </section>
  );
}
