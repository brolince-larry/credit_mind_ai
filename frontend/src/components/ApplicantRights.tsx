import { useState, type FormEvent, type ReactNode } from "react";
import type { Api, AssessmentRecord, Notice, Repayment } from "../api";
import { useConfirm } from "../feedback";
import { when } from "../format";

const OUTCOME_TEXT: Record<Repayment, string> = { repaid: "Repaid", late: "Paid late", defaulted: "Defaulted" };

function TextAction({ label, button, hint, send }: {
  label: string;
  button: string;
  hint: ReactNode;
  send: (text: string) => Promise<void>;
}) {
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await send(text.trim());
      setText("");
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit}>
      <label>
        {label}
        <textarea rows={3} maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} required />
      </label>
      <p className="hint">{hint}</p>
      {error && <p role="alert" className="error">{error}</p>}
      <button type="submit" className="primary" disabled={busy}>{button}</button>
    </form>
  );
}

function Letter({ notice }: { notice: Notice }) {
  return (
    <section className="notice">
      {notice.example && <p><strong>Draft: example wording, not approved for applicants.</strong></p>}
      <h2>{notice.lender}</h2>
      <p>Application {notice.application_id} · {new Date().toLocaleDateString()}</p>
      <p><strong>{notice.outcome}</strong></p>
      <p>{notice.explanation}</p>
      {notice.flagged.length > 0 && (
        <>
          <p>Our assessment tool also noted:</p>
          <ul>{notice.flagged.map((point) => <li key={point}>{point}</li>)}</ul>
        </>
      )}
      <p>
        A computer model helped assess your application. A person made the decision. You may ask for a different
        officer to review it within {notice.review_days} days, and to correct any information that is wrong.
      </p>
      <p>Contact: {notice.contact}{notice.consent_reference && ` · Your consent reference: ${notice.consent_reference}`}</p>
    </section>
  );
}

interface Props {
  api: Api;
  record: AssessmentRecord;
  canAct: boolean;
  onChange: () => Promise<void>;
}

export default function ApplicantRights({ api, record, canAct, onChange }: Props) {
  const [notice, setNotice] = useState<Notice>();
  const [error, setError] = useState("");
  const decided = record.decisions.length > 0;
  const [ask, dialog] = useConfirm();

  async function outcome(value: Repayment) {
    const sure = await ask({ title: `Record "${OUTCOME_TEXT[value].toLowerCase()}"?`, action: "Yes, record it",
      message: "It is kept on record and used to check how good the model is." });
    if (sure === null) return;
    setError("");
    try {
      await api.recordOutcome(record.id, value);
      await onChange();
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  async function withdraw() {
    if (!record.consent_reference) return;
    const sure = await ask({ title: "Withdraw consent?", action: "Yes, withdraw", danger: true,
      message: "This records that the applicant withdrew consent. It cannot be undone." });
    if (sure === null) return;
    try {
      await api.withdrawConsent(record.application_id, record.consent_reference);
      await onChange();
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  return (
    <section className="card rights">
      {dialog}
      <h2>Applicant</h2>
      <p>
        Consent: {record.consent_reference ?? "not recorded"}
        {record.consent_withdrawn && " (withdrawn)"}
      </p>
      {record.reviews.map((review) => (
        <p key={review.created_at}>
          <strong>Review requested</strong> {when(review.created_at)}, recorded by {review.recorded_by}: {review.statement}
        </p>
      ))}
      {canAct && decided && !record.review_open && (
        <>
          <TextAction
            label="Explanation for the applicant"
            button="Create notice"
            hint="Write it to the applicant, in plain words. At least 20 characters. A copy is kept."
            send={async (text) => setNotice(await api.issueNotice(record.id, text))}
          />
          <details>
            <summary>The applicant asks for a review</summary>
            <TextAction
              label="What the applicant says"
              button="Record review request"
              hint="A different officer will have to decide."
              send={async (text) => { setNotice(undefined); await api.requestReview(record.id, text); await onChange(); }}
            />
          </details>
        </>
      )}
      {record.decisions.at(-1)?.decision === "approve" && (
        <div className="outcome">
          <p>
            <strong>Repayment:</strong>{" "}
            {record.outcomes.length ? OUTCOME_TEXT[record.outcomes.at(-1)!.outcome] : "not yet known"}
          </p>
          {canAct && (
            <p>
              {(["repaid", "late", "defaulted"] as const).map((value) => (
                <button key={value} type="button" onClick={() => outcome(value)}>Record {OUTCOME_TEXT[value].toLowerCase()}</button>
              ))}
            </p>
          )}
        </div>
      )}
      {notice && (
        <>
          <Letter notice={notice} />
          <button type="button" onClick={() => window.print()}>Print</button>
        </>
      )}
      {canAct && record.consent_reference && !record.consent_withdrawn && (
        <p><button type="button" onClick={withdraw}>Withdraw consent</button></p>
      )}
      {error && <p role="alert" className="error">{error}</p>}
    </section>
  );
}
