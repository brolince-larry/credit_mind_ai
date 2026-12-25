import type { Summary } from "../api";
import { percent, STATUS_TEXT, when } from "../format";

export default function RecentList({ rows, onOpen }: { rows: Summary[]; onOpen: (id: string) => void }) {
  return (
    <section className="card">
      <h2>Recent assessments</h2>
      {rows.length === 0 ? (
        <p className="hint">Nothing assessed yet.</p>
      ) : (
        <table>
          <thead>
            <tr><th>Application</th><th>Assessed</th><th>By</th><th>Score</th><th>Status</th><th>Decision</th></tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <td><button className="link" onClick={() => onOpen(row.id)}>{row.application_id}</button></td>
                <td>{when(row.created_at)}</td>
                <td>{row.created_by}</td>
                <td>{row.probability === null ? "none" : percent(row.probability)}</td>
                <td>{STATUS_TEXT[row.status]}</td>
                <td>{row.decision ?? "awaiting"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
