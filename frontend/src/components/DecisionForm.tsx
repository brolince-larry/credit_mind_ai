import { useState, type FormEvent } from "react";
import type { Choice } from "../api";
import { useConfirm } from "../feedback";

export default function DecisionForm({ onSave }: { onSave: (c: Choice, reason: string) => Promise<void> }) {
  const [choice, setChoice] = useState<Choice | "">("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [ask, dialog] = useConfirm();

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!choice || !reason.trim()) {
      setError("Choose a decision and give a reason.");
      return;
    }
    setError("");
    const sure = await ask({ title: `Record the decision: ${choice}?`, action: "Yes, record it",
      message: "It is saved under your name and cannot be edited." });
    if (sure === null) return;
    setBusy(true);
    try {
      await onSave(choice, reason.trim());
      setChoice("");
      setReason("");
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate>
      {dialog}
      <fieldset>
        <legend>Your decision</legend>
        {(["approve", "decline", "refer"] as const).map((option) => (
          <label key={option} className="choice">
            <input type="radio" name="decision" checked={choice === option} onChange={() => setChoice(option)} />
            {option[0].toUpperCase() + option.slice(1)}
          </label>
        ))}
      </fieldset>
      <label>
        Reason
        <textarea value={reason} maxLength={2000} rows={3} onChange={(e) => setReason(e.target.value)} />
      </label>
      <p className="hint">Saved under your name. It cannot be edited; to change it, record a new decision.</p>
      {error && <p role="alert" className="error">{error}</p>}
      <button type="submit" disabled={busy}>Record decision</button>
    </form>
  );
}
