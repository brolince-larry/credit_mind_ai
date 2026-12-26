import { useState } from "react";
import type { Api, CollectionItem, QueueState } from "../api";
import { money, when } from "../format";
import { href } from "../router";
import { useLoad } from "../useLoad";

const STATE_TEXT: Record<QueueState, string> = {
  broken_promise: "Broken promise", not_contacted: "Not contacted", follow_up: "Follow up", promised: "Promised",
};
const PROMISE_TEXT = { kept: "kept", pending: "pending", broken: "not kept" };

function Row({ item }: { item: CollectionItem }) {
  return (
    <tr>
      <td>
        <a href={href({ page: "customer", id: String(item.application_id) })}>{item.full_name ?? `Applicant ${item.application_id}`}</a>
        <div className="hint">{item.phone ? (item.phone.includes("*") ? item.phone : <a href={`tel:+${item.phone}`}>+{item.phone}</a>) : "No phone recorded"}</div>
      </td>
      <td>
        <span className={`status ${item.state}`}>{STATE_TEXT[item.state]}</span>
        {item.disputed && <div className="hint">Disputed</div>}
      </td>
      <td className="num">{item.days_overdue}</td>
      <td className="num">{money(item.arrears)}<div className="hint">of {money(item.balance)} owed</div></td>
      <td>
        {item.promise && (
          <div>{item.promise.amount ? money(item.promise.amount) : "Payment"} by {item.promise.promised_on}, {PROMISE_TEXT[item.promise.status]}</div>
        )}
        {item.last_note ? (
          <div className="hint">{item.last_note.note} ({item.last_note.recorded_by}, {when(item.last_note.created_at)})</div>
        ) : <div className="hint">No notes</div>}
      </td>
      <td><a href={href({ page: "loan", id: item.loan_id })}>Open loan</a></td>
    </tr>
  );
}

export default function Collections({ api }: { api: Api }) {
  const { data, error } = useLoad(api.collections, "collections");
  const [only, setOnly] = useState<QueueState | "all">("all");
  const shown = data?.items.filter((item) => only === "all" || item.state === only) ?? [];

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Collections</h1>
          <p className="hint">Overdue loans, the most urgent first{data && `. ${money(data.arrears)} overdue in all`}</p>
        </div>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {!data ? !error && <p role="status" className="hint">Loading…</p> : (
        <>
          <div className="toolbar">
            <div className="tabs">
              <button aria-pressed={only === "all"} onClick={() => setOnly("all")}>All ({data.items.length})</button>
              {(Object.keys(STATE_TEXT) as QueueState[]).map((state) => (
                <button key={state} aria-pressed={only === state} onClick={() => setOnly(state)}>{STATE_TEXT[state]} ({data.counts[state]})</button>
              ))}
            </div>
          </div>
          <section className="card table-card">
            {shown.length === 0 ? <p className="empty">Nothing here to follow up.</p> : (
              <table>
                <thead><tr><th>Customer</th><th>State</th><th className="num">Days late</th><th className="num">Overdue</th><th>Promise and last note</th><th /></tr></thead>
                <tbody>{shown.map((item) => <Row key={item.loan_id} item={item} />)}</tbody>
              </table>
            )}
          </section>
        </>
      )}
    </>
  );
}
