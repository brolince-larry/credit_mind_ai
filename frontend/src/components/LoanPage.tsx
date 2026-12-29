import { useState, type FormEvent } from "react";
import type { Api, LoanNote } from "../api";
import { useConfirm } from "../feedback";
import { money, toCents, when } from "../format";
import { href } from "../router";
import { useLoad } from "../useLoad";
import { Cost } from "./LoanOffer";
import { LOAN_TEXT } from "./Loans";
import MpesaPanel from "./Mpesa";

const NOTE_TEXT: Record<LoanNote["kind"], string> = { contact: "Contact", promise: "Promise to pay", dispute: "Dispute" };

interface Props { api: Api; id: string; canPay: boolean; canNote: boolean }

export default function LoanPage({ api, id, canPay, canNote }: Props) {
  const { data: loan, error, reload } = useLoad(() => api.loan(id), `loan:${id}`);
  const { data: mpesa } = useLoad(api.mpesa, "mpesa");
  const [payment, setPayment] = useState({ amount: "", reference: "" });
  const [note, setNote] = useState({ kind: "contact" as LoanNote["kind"], note: "", promised_on: "", amount: "" });
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const [ask, dialog] = useConfirm();

  async function attempt(action: () => Promise<unknown>) {
    setProblem("");
    setBusy(true);
    try {
      await action();
      await reload();
    } catch (failure) {
      setProblem((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function pay(event: FormEvent) {
    event.preventDefault();
    const sure = await ask({ title: `Record ${money(toCents(payment.amount))} received?`, action: "Yes, record it",
      message: `Reference ${payment.reference.trim()}. A payment cannot be deleted; a mistake is corrected by reversing it.` });
    if (sure === null) return;
    void attempt(async () => {
      await api.pay(id, toCents(payment.amount), payment.reference.trim());
      setPayment({ amount: "", reference: "" });
    });
  }

  function addNote(event: FormEvent) {
    event.preventDefault();
    void attempt(async () => {
      const promise = note.kind === "promise";
      await api.addLoanNote(id, note.kind, note.note.trim(), promise ? note.promised_on : null, promise ? toCents(note.amount) : null);
      setNote({ ...note, note: "", promised_on: "", amount: "" });
    });
  }

  async function reverse(paymentId: string) {
    const reason = await ask({ title: "Reverse this payment?", action: "Yes, reverse", danger: true,
      reason: "Why is it being reversed?",
      message: "The amount becomes owed again. The payment and the reversal both stay on record." });
    if (reason) void attempt(() => api.reversePayment(paymentId, reason));
  }

  return (
    <>
      {dialog}
      <p className="crumb"><a href={href({ page: "loans" })}>← Loans</a></p>
      {error && <p role="alert" className="error">{error}</p>}
      {!loan ? !error && <p role="status" className="hint">Loading…</p> : (
        <>
          <div className="page-head">
            <h1>Loan for applicant {loan.application_id}</h1>
            <span className={`status ${loan.status}`}>{LOAN_TEXT[loan.status]}</span>
          </div>
          <div className="two">
            <section className="card">
              <h2>Where it stands</h2>
              <dl className="counts">
                <dt>Paid</dt><dd>{money(loan.paid)}</dd>
                <dt>Still owed</dt><dd>{money(loan.balance)}</dd>
                <dt>Overdue</dt><dd>{money(loan.arrears)}{loan.days_overdue ? ` (${loan.days_overdue} days)` : ""}</dd>
                <dt>Next instalment</dt><dd>{loan.next_due ? `${money(loan.next_due.amount)} on ${loan.next_due.due}` : "none"}</dd>
              </dl>
              <p>
                <a href={href({ page: "assessment", id: loan.assessment_id })}>Assessment behind this loan</a> ·{" "}
                <a href={href({ page: "customer", id: String(loan.application_id) })}>Customer page</a> ·{" "}
                <a href={href({ page: "statement", id })}>Statement</a>
              </p>
            </section>
            <section className="card">
              <h2>{loan.terms.product_name}</h2>
              <Cost quote={loan.terms} />
              <p className="hint">Disbursed {loan.disbursed_on} by {loan.disbursed_by}. Agreement {loan.agreement_reference}.</p>
            </section>
          </div>
          {problem && <p role="alert" className="error">{problem}</p>}
          {canPay && mpesa?.enabled && (
            <MpesaPanel api={api} loanId={id} requests={loan.mpesa} simulated={mpesa.simulated}
              canSend={loan.status !== "closed"} onChange={reload} />
          )}
          <section className="card table-card">
            <h2>Payments</h2>
            {canPay && loan.status !== "closed" && (
              <form onSubmit={pay} className="grid">
                <label>Amount received (KSh)<input type="number" min="0.01" step="0.01" required value={payment.amount} onChange={(e) => setPayment({ ...payment, amount: e.target.value })} /></label>
                <label>Payment reference<input required minLength={3} maxLength={100} value={payment.reference} onChange={(e) => setPayment({ ...payment, reference: e.target.value })} /></label>
                <div><button type="submit" className="primary" disabled={busy}>Record payment</button></div>
              </form>
            )}
            {loan.payments.length === 0 ? <p className="empty">Nothing received yet.</p> : (
              <table>
                <thead><tr><th>When</th><th>Reference</th><th>By</th><th className="num">Amount</th><th /></tr></thead>
                <tbody>
                  {loan.payments.map((p) => (
                    <tr key={p.id}>
                      <td>{when(p.created_at)}</td>
                      <td>{p.reverses ? `Reversal: ${p.reason}` : p.reference}</td>
                      <td>{p.recorded_by}</td>
                      <td className="num">{money(p.amount)}</td>
                      <td>
                        {!p.reverses && <a className="receipt" href={href({ page: "receipt", id: p.id })}>Receipt</a>}
                        {p.reversed ? " Reversed" : canPay && !p.reverses && <button type="button" onClick={() => reverse(p.id)}>Reverse</button>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
          <section className="card table-card">
            <h2>Schedule</h2>
            <table>
              <thead><tr><th>No.</th><th>Due</th><th className="num">Instalment</th><th className="num">Of which interest and fees</th></tr></thead>
              <tbody>
                {loan.schedule.map((row) => (
                  <tr key={row.number}>
                    <td>{row.number}</td><td>{row.due}</td>
                    <td className="num">{money(row.amount)}</td><td className="num">{money(row.interest + row.fee)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          <section className="card">
            <h2>Contact, promises and disputes</h2>
            {loan.notes.map((n) => (
              <p key={n.id}>
                <strong>{NOTE_TEXT[n.kind]}</strong> {when(n.created_at)}, {n.recorded_by}: {n.note}
                {n.promised_on && ` (promised ${n.promised_amount ? `${money(n.promised_amount)} ` : ""}by ${n.promised_on})`}
              </p>
            ))}
            {canNote && (
              <form onSubmit={addNote}>
                <label>Type
                  <select value={note.kind} onChange={(e) => setNote({ ...note, kind: e.target.value as LoanNote["kind"] })}>
                    {Object.entries(NOTE_TEXT).map(([value, text]) => <option key={value} value={value}>{text}</option>)}
                  </select>
                </label>
                {note.kind === "promise" && (
                  <>
                    <label>Promised amount (KSh)<input type="number" min="0.01" step="0.01" required value={note.amount} onChange={(e) => setNote({ ...note, amount: e.target.value })} /></label>
                    <label>Promised date<input type="date" required value={note.promised_on} onChange={(e) => setNote({ ...note, promised_on: e.target.value })} /></label>
                  </>
                )}
                <label>Note<textarea rows={2} maxLength={2000} required value={note.note} onChange={(e) => setNote({ ...note, note: e.target.value })} /></label>
                <button type="submit" disabled={busy}>Add note</button>
              </form>
            )}
          </section>
        </>
      )}
    </>
  );
}
