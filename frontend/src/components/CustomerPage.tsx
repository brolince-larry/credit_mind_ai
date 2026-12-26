import { useState, type FormEvent } from "react";
import type { Api, Customer } from "../api";
import { DECISION_TEXT, money, percent, STATUS_TEXT, when } from "../format";
import { href } from "../router";
import { useLoad } from "../useLoad";
import Identity from "./Identity";
import { LOAN_TEXT } from "./Loans";

function Details({ api, customer, onSaved }: { api: Api; customer: Customer; onSaved: () => Promise<void> }) {
  const [name, setName] = useState(customer.details?.full_name ?? "");
  const [phone, setPhone] = useState(customer.details?.phone ?? "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function save(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api.saveCustomer(String(customer.application_id), name.trim(), phone.trim());
      await onSaved();
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="grid">
      <label>Full name<input required minLength={2} maxLength={100} value={name} onChange={(e) => setName(e.target.value)} /></label>
      <label>Phone<input type="tel" required minLength={9} maxLength={20} value={phone} onChange={(e) => setPhone(e.target.value)} /></label>
      <div><button type="submit" className="primary" disabled={busy}>Save details</button></div>
      {error && <p role="alert" className="error">{error}</p>}
    </form>
  );
}

export default function CustomerPage({ api, id, canEdit }: { api: Api; id: string; canEdit: boolean }) {
  const { data: customer, error, reload } = useLoad(() => api.customer(id), id);
  const details = customer?.details;
  const loans = customer?.loans ?? [];
  const payments = loans.flatMap((loan) => loan.payments.map((p) => ({ ...p, product: loan.terms.product_name })))
    .sort((a, b) => b.created_at.localeCompare(a.created_at));
  const notes = loans.flatMap((loan) => loan.notes).sort((a, b) => b.created_at.localeCompare(a.created_at));
  const total = (key: "balance" | "arrears" | "paid") => loans.reduce((sum, loan) => sum + loan[key], 0);

  return (
    <>
      <p className="crumb"><a href={href({ page: "customers" })}>← Customers</a></p>
      {error && <p role="alert" className="error">{error}</p>}
      {!customer ? !error && <p role="status" className="hint">Loading…</p> : (
        <>
          <div className="page-head">
            <div>
              <h1>{details?.full_name ?? `Customer ${customer.application_id}`}</h1>
              <p className="hint">Customer number {customer.application_id}{details && ` · ${details.phone}`}</p>
            </div>
          </div>
          {loans.length > 0 && (
            <div className="tiles">
              <div className="card tile"><span>Still owed</span><strong>{money(total("balance"))}</strong></div>
              <div className="card tile"><span>Overdue now</span><strong>{money(total("arrears"))}</strong></div>
              <div className="card tile"><span>Paid so far</span><strong>{money(total("paid"))}</strong></div>
            </div>
          )}
          <section className="card">
            <h2>Details</h2>
            {canEdit ? <Details key={details?.created_at ?? "new"} api={api} customer={customer} onSaved={reload} />
              : <p>{details ? `${details.full_name}, ${details.phone}` : "No name or phone recorded."}</p>}
            {details && <p className="hint">Last changed by {details.recorded_by}, {when(details.created_at)}. Earlier versions are kept.</p>}
          </section>
          <Identity api={api} id={id} identity={customer.identity} canCheck={canEdit} hasDetails={!!details} onSaved={reload} />
          <section className="card table-card">
            <h2>Loans</h2>
            {loans.length === 0 ? <p className="empty">No loans yet.</p> : (
              <table>
                <thead><tr><th>Product</th><th>State</th><th className="num">Lent</th><th className="num">Still owed</th><th>Disbursed</th></tr></thead>
                <tbody>
                  {loans.map((loan) => (
                    <tr key={loan.id}>
                      <td><a href={href({ page: "loan", id: loan.id })}>{loan.terms.product_name}</a></td>
                      <td><span className={`status ${loan.status}`}>{LOAN_TEXT[loan.status]}</span></td>
                      <td className="num">{money(loan.terms.principal)}</td>
                      <td className="num">{money(loan.balance)}</td>
                      <td>{loan.disbursed_on}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
          <section className="card table-card">
            <h2>Assessments</h2>
            <table>
              <thead><tr><th>Assessed</th><th>Status</th><th className="num">Model risk</th><th>Decision</th><th>By</th></tr></thead>
              <tbody>
                {customer.assessments.map((row) => (
                  <tr key={row.id}>
                    <td><a href={href({ page: "assessment", id: row.id })}>{when(row.created_at)}</a></td>
                    <td><span className={`status ${row.status}`}>{STATUS_TEXT[row.status]}</span></td>
                    <td className="num">{row.probability === null ? "no score" : percent(row.probability)}</td>
                    <td>{row.decision ? <span className={`status ${row.decision}`}>{DECISION_TEXT[row.decision]}</span> : "Awaiting"}</td>
                    <td>{row.created_by}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          {payments.length > 0 && (
            <section className="card table-card">
              <h2>Payments</h2>
              <table>
                <thead><tr><th>When</th><th>Reference</th><th>Loan</th><th className="num">Amount</th></tr></thead>
                <tbody>
                  {payments.map((p) => (
                    <tr key={p.id}>
                      <td>{when(p.created_at)}</td>
                      <td>{p.reverses ? `Reversal: ${p.reason}` : p.reference}</td>
                      <td>{p.product}</td>
                      <td className="num">{money(p.amount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}
          {notes.length > 0 && (
            <section className="card">
              <h2>Contact history</h2>
              {notes.map((n) => <p key={n.id}>{when(n.created_at)}, {n.recorded_by}: {n.note}</p>)}
            </section>
          )}
        </>
      )}
    </>
  );
}
