import { useState, type FormEvent } from "react";
import type { Api } from "../api";
import { DECISION_TEXT, percent, STATUS_TEXT, when } from "../format";
import { href } from "../router";
import { useLoad } from "../useLoad";

const PAGE = 25;
const MAX = 200; // the server's limit

export type View = "awaiting" | "review" | "all";

export default function Queue({ api, initial = "awaiting" }: { api: Api; initial?: View }) {
  const [view, setView] = useState<View>(initial);
  const awaiting = view === "awaiting";
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [limit, setLimit] = useState(PAGE);
  const { data: rows, error, loading } = useLoad(
    () => api.list({ awaiting, review: view === "review", applicationId: search, limit }),
    `queue:${view} ${search} ${limit}`);

  function find(event: FormEvent) {
    event.preventDefault();
    setSearch(typed.trim());
    setLimit(PAGE);
  }

  const tab = (value: View, text: string) => (
    <button type="button" aria-pressed={view === value}
      onClick={() => { setView(value); setLimit(PAGE); }}>{text}</button>
  );

  return (
    <>
      <div className="page-head"><div><h1>Work queue</h1><p className="hint">Applications and their decisions</p></div></div>
      <div className="toolbar">
        <div className="tabs">{tab("awaiting", "Awaiting decision")}{tab("review", "Review requested")}{tab("all", "All assessments")}</div>
        <form onSubmit={find} role="search">
          <input aria-label="Application ID" placeholder="Application ID" inputMode="numeric"
            value={typed} onChange={(e) => setTyped(e.target.value.replace(/\D/g, ""))} />
          <button type="submit">Find</button>
        </form>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      <section className="card table-card" aria-busy={loading}>
        {!rows ? <p role="status" className="hint">{error ? "Nothing to show." : "Loading…"}</p>
          : rows.length === 0 ? (
            <p className="empty">
              {search ? `No matching assessment for application ${search}.`
                : awaiting ? "Nothing is waiting for a decision."
                : view === "review" ? "No reviews are waiting." : "Nothing assessed yet."}
            </p>
          ) : (
            <table>
              <thead>
                <tr><th>Application</th><th>Status</th><th className="num">Model risk</th><th>Decision</th><th>Assessed</th><th>By</th></tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id}>
                    <td><a href={href({ page: "assessment", id: row.id })}>{row.application_id}</a></td>
                    <td><span className={`status ${row.status}`}>{STATUS_TEXT[row.status]}</span></td>
                    <td className="num">{row.probability === null ? "no score" : percent(row.probability)}</td>
                    <td>{row.decision ? <span className={`status ${row.decision}`}>{DECISION_TEXT[row.decision]}</span> : <span className="hint">Awaiting</span>}</td>
                    <td>{when(row.created_at)}</td>
                    <td>{row.created_by}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
      </section>
      {rows?.length === limit && limit < MAX && (
        <button onClick={() => setLimit(Math.min(limit + PAGE, MAX))}>Show more</button>
      )}
      {rows?.length === MAX && <p className="hint">Showing the newest {MAX}. Search by application ID for older ones.</p>}
    </>
  );
}
