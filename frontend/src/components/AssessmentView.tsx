import type { AssessmentRecord, Check, Choice } from "../api";
import { percent, STATUS_TEXT, when } from "../format";
import DecisionForm from "./DecisionForm";
import Factors from "./Factors";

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

  return (
    <article>
      <section className="card">
        <h2>Application {record.application_id}</h2>
        <p className={`status ${result.status}`}>{STATUS_TEXT[result.status]}</p>
        {result.model ? (
          <p>
            <span className="score">{percent(result.model.probability_of_default)}</span> model probability of default
            {limit !== undefined && ` (review above ${percent(limit)})`}
          </p>
        ) : (
          <p><strong>No model score.</strong></p>
        )}
        {result.warnings.map((warning) => <p key={warning} className="warning">⚠ {warning}</p>)}
        <p className="hint">
          Assessed {when(record.created_at)} by {record.created_by} · model {record.model_version} · policy{" "}
          {record.policy_version}
        </p>
      </section>

      <section className="card">
        <h3>Policy checks</h3>
        <table>
          <tbody>
            {result.checks.map((check) => (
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

      <section className="card">
        <h3>Decisions</h3>
        {record.decisions.length === 0 && <p className="hint">No decision recorded yet.</p>}
        <ul>
          {record.decisions.map((d) => (
            <li key={d.created_at}>
              <strong>{d.decision}</strong> by {d.decided_by}, {when(d.created_at)}: {d.reason}
            </li>
          ))}
        </ul>
        {onDecide && <DecisionForm onSave={onDecide} />}
      </section>
    </article>
  );
}
