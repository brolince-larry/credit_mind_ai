import { useState, type FormEvent } from "react";
import type { Api, FraudFlag } from "../api";
import { useConfirm } from "../feedback";
import { when } from "../format";
import { href } from "../router";
import { useLoad } from "../useLoad";

type View = "open" | "confirmed" | "dismissed";
const VIEWS: [View, string][] = [["open", "To review"], ["confirmed", "Confirmed concerns"], ["dismissed", "Dismissed"]];
const SEVERITY = { high: ["needs_attention", "High"], medium: ["needs_review", "Medium"], low: ["failed", "Low"] } as const;

function Flag({ api, flag, onReviewed }: { api: Api; flag: FraudFlag; onReviewed: () => Promise<void> }) {
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [ask, dialog] = useConfirm();
  const [tone, level] = SEVERITY[flag.severity];

  async function submit(event: FormEvent) {
    event.preventDefault();
    // which of the two buttons was pressed
    const verdict = (event.nativeEvent as SubmitEvent).submitter?.getAttribute("value") as "confirmed" | "dismissed";
    const sure = await ask(verdict === "confirmed"
      ? { title: "Record this as a concern?", action: "Yes, record the concern", danger: true,
          message: "It is saved under your name. Nothing is changed or blocked automatically; follow it up yourself." }
      : { title: "Dismiss this flag?", action: "Yes, dismiss it", message: "Your reason is saved under your name." });
    if (sure === null) return;
    setError("");
    setBusy(true);
    try {
      await api.reviewFlag(flag.key, verdict, note.trim());
      setNote("");
      await onReviewed();
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card flag">
      {dialog}
      <div className="toolbar"><h2>{flag.title}</h2><span className={`status ${tone}`}>{level}</span></div>
      <p>{flag.explanation}</p>
      <p className="hint">
        Customers:{" "}
        {flag.customers.map((c, i) => (
          <span key={c.application_id}>
            {i > 0 && ", "}
            <a href={href({ page: "customer", id: String(c.application_id) })}>{c.full_name ?? c.application_id}</a>
          </span>
        ))}
        {flag.staff.length > 0 && <> · Staff involved: {flag.staff.join(", ")}</>} · {when(flag.at)}
      </p>
      {flag.review && (
        <p className="waiting">
          <strong>{flag.review.verdict === "confirmed" ? "Confirmed" : "Dismissed"}</strong> by {flag.review.reviewed_by},{" "}
          {when(flag.review.created_at)}: {flag.review.note}
        </p>
      )}
      {flag.own ? <p className="hint">This involves your own work, so someone else must review it.</p> : (
        <details>
          <summary>{flag.review ? "Review again" : "Review this flag"}</summary>
          <form onSubmit={submit}>
            <label>What you checked and found
              <textarea rows={2} required minLength={3} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />
            </label>
            <button type="submit" value="dismissed" disabled={busy}>Dismiss</button>{" "}
            <button type="submit" value="confirmed" className="primary" disabled={busy}>Confirm concern</button>
          </form>
        </details>
      )}
      {error && <p role="alert" className="error">{error}</p>}
    </section>
  );
}

export default function Fraud({ api }: { api: Api }) {
  const { data, error, reload } = useLoad(api.fraudFlags, "fraud");
  const [view, setView] = useState<View>("open");
  const of = (wanted: View) => data?.filter((f) => (f.review?.verdict ?? "open") === wanted) ?? [];

  return (
    <>
      <div className="page-head">
        <div><h1>Fraud flags</h1><p className="hint">Warning signs to check. A flag is not proof of anything.</p></div>
      </div>
      <p className="tabs">
        {VIEWS.map(([value, text]) => (
          <button key={value} type="button" aria-pressed={view === value} onClick={() => setView(value)}>
            {text} ({of(value).length})
          </button>
        ))}
      </p>
      {error && <p role="alert" className="error">{error}</p>}
      {!data ? !error && <p role="status" className="hint">Loading…</p>
        : of(view).length === 0 ? <p className="card">Nothing here.</p>
          : of(view).map((flag) => <Flag key={flag.key} api={api} flag={flag} onReviewed={reload} />)}
    </>
  );
}
