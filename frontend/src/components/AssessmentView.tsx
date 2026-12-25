import type { AssessmentRecord, Check, Choice } from "../api";
import { DECISION_TEXT, percent, STATUS_TEXT, when } from "../format";
import DecisionForm from "./DecisionForm";
import Factors from "./Factors";
import RiskMeter from "./RiskMeter";

const CHECK_TEXT: Record<Check["status"], string> = {
  pass: "✓ Within limit",
  review: "! Review",
  cannot_assess: "? Cannot assess",
};

interface Props {
  record: AssessmentRecord;
  onDecide?: (choice: Choice, reason: string) => Promise<void>; // absent for read-only users
}

export default function AssessmentView({ record, onDecide }: Props) {
  const { result } = record;
  const limit = result.checks.find((c) => c.check === "model_risk")?.limit;
  // problems first: they are what the officer has to deal with
  const checks = [...result.checks].sort((a, b) => Number(a.status === "pass") - Number(b.status === "pass"));

  return (
    <article>
      <div className="page-head">
        <h1>Application {record.application_id}</h1>
        <span className={`status ${result.status}`}>{STATUS_TEXT[result.status]}</span>
      </div>
      <p className="hint">
        Assessed {when(record.created_at)} by {record.created_by} · model {record.model_version} · policy{" "}
        {record.policy_version}
      </p>
      {record.review_open && (
        <p className="warning">⚠ The applicant asked for a review. Someone who has not decided this application before must decide it.</p>
      )}
      {record.consent_withdrawn && (
        <p className="warning">⚠ The applicant withdrew consent. Do not use this data further.</p>
      )}
      {result.warnings.map((warning) => <p key={warning} className="warning">⚠ {warning}</p>)}

      <div className="split">
        <div>
          <section className="card">
            <h2>Model probability of default</h2>
            {result.model ? (
              <>
                <p className="score">{percent(result.model.probability_of_default)}</p>
                <RiskMeter value={result.model.probability_of_default} limit={limit} />
              </>
            ) : (
              <p><strong>No model score.</strong></p>
            )}
          </section>

          <section className="card">
            <h2>Policy checks</h2>
            <table>
              <tbody>
                {checks.map((check) => (
                  <tr key={check.check}>
                    <td className={`check ${check.status}`}>{CHECK_TEXT[check.status]}</td>
                    <td>{check.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          {result.explanation && (
            <Factors increases={result.explanation.increases_risk} reduces={result.explanation.reduces_risk} />
          )}
        </div>

        <section className="card decisions">
          <h2>Decision</h2>
          {record.decisions.length === 0 && <p className="hint">No decision recorded yet.</p>}
          <ul className="history">
            {record.decisions.map((d) => (
              <li key={d.created_at}>
                <strong>{DECISION_TEXT[d.decision]}</strong> by {d.decided_by}
                <span className="hint">{when(d.created_at)}</span>
                {d.reason}
              </li>
            ))}
          </ul>
          {onDecide ? <DecisionForm onSave={onDecide} /> : <p className="hint">Your role cannot record decisions.</p>}
        </section>
      </div>
    </article>
  );
}
