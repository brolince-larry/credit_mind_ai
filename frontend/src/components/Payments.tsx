import { useState, type FormEvent } from "react";
import type { Api, PaymentQuery } from "../api";
import { money, when } from "../format";
import { href } from "../router";
import { useLoad } from "../useLoad";
import { Reconcile } from "./Mpesa";

const PERIODS = [[7, "Last 7 days"], [30, "Last 30 days"], [90, "Last 90 days"], [365, "Last 12 months"]] as const;
const METHODS = [["all", "All"], ["mpesa", "M-PESA"], ["staff", "Recorded by staff"]] as const;
const REQUEST_TEXT = { waiting: "Waiting", failed: "Failed", unconfirmed: "Unconfirmed", needs_attention: "Needs attention", paid: "Paid" };

export default function Payments({ api, canReconcile }: { api: Api; canReconcile: boolean }) {
  const [query, setQuery] = useState<PaymentQuery>({ days: 30, method: "all", text: "" });
  const [typed, setTyped] = useState("");
  const { data, error, loading } = useLoad(() => api.payments(query), `payments:${JSON.stringify(query)}`);

  function find(event: FormEvent) {
    event.preventDefault();
    setQuery({ ...query, text: typed.trim() });
  }

  return (
    <>
      <div className="page-head">
        <div><h1>Payments</h1><p className="hint">Money received, and M-PESA requests that did not arrive</p></div>
        <select className="period" aria-label="Period" value={query.days} onChange={(e) => setQuery({ ...query, days: Number(e.target.value) })}>
          {PERIODS.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
        </select>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {data && (
        <div className="tiles">
          <div className="card tile"><span>Received</span><strong>{money(data.totals.received)}</strong></div>
          <div className="card tile"><span>Reversed</span><strong>{money(data.totals.reversed)}</strong></div>
          <div className="card tile"><span>Net</span><strong>{money(data.totals.received - data.totals.reversed)}</strong><span className="hint">{data.totals.count} {data.totals.count === 1 ? "entry" : "entries"}</span></div>
        </div>
      )}
      <div className="toolbar">
        <div className="tabs">
          {METHODS.map(([value, text]) => (
            <button key={value} aria-pressed={query.method === value} onClick={() => setQuery({ ...query, method: value })}>{text}</button>
          ))}
        </div>
        <form onSubmit={find} role="search">
          <input type="search" aria-label="Reference, name or customer number" placeholder="Reference or name"
            maxLength={100} value={typed} onChange={(e) => setTyped(e.target.value)} />
          <button type="submit">Find</button>
        </form>
      </div>
      <section className="card table-card" aria-busy={loading}>
        {!data ? <p role="status" className="hint">{error ? "Nothing to show." : "Loading…"}</p>
          : data.payments.length === 0 ? <p className="empty">No payments match.</p> : (
            <table>
              <thead><tr><th>When</th><th>Customer</th><th>Reference</th><th>Method</th><th className="num">Amount</th><th /></tr></thead>
              <tbody>
                {data.payments.map((p) => (
                  <tr key={p.id}>
                    <td>{when(p.created_at)}</td>
                    <td><a href={href({ page: "loan", id: p.loan_id })}>{p.full_name ?? p.application_id}</a></td>
                    <td>{p.reverses ? `Reversal: ${p.reason}` : p.reference}{p.reversed && <span className="hint"> (reversed)</span>}</td>
                    <td>{p.method === "mpesa" ? "M-PESA" : "Staff"}<div className="hint">{p.recorded_by}</div></td>
                    <td className="num">{money(p.amount)}</td>
                    <td>{!p.reverses && <a href={href({ page: "receipt", id: p.id })}>Receipt</a>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
      </section>
      {data && data.totals.count > data.payments.length && <p className="hint">Showing the newest {data.payments.length}. The totals cover all {data.totals.count}.</p>}
      {!!data?.requests.length && (
        <section className="card table-card">
          <h2>M-PESA requests not completed</h2>
          <table>
            <thead><tr><th>Sent</th><th>Phone</th><th>By</th><th>State</th><th className="num">Amount</th><th /></tr></thead>
            <tbody>
              {data.requests.map((r) => (
                <tr key={r.checkout_request_id}>
                  <td>{when(r.created_at)}</td><td>{r.phone}</td><td>{r.requested_by}</td>
                  <td><span className={`status ${r.status}`}>{REQUEST_TEXT[r.status]}</span></td>
                  <td className="num">{money(r.amount)}</td>
                  <td><a href={href({ page: "loan", id: r.loan_id })}>Open loan</a></td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      {canReconcile && <Reconcile api={api} />}
    </>
  );
}
