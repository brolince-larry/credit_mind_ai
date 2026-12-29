import { useState, type FormEvent } from "react";
import type { Api, MpesaRequest, Reconciliation } from "../api";
import { useConfirm } from "../feedback";
import { money, toCents, when } from "../format";

const STATUS: Record<MpesaRequest["status"], string> = {
  waiting: "Waiting for the customer",
  paid: "Paid",
  failed: "Not paid",
  unconfirmed: "Not yet confirmed",
  needs_attention: "Needs attention: check the M-PESA statement",
};

interface Props {
  api: Api;
  loanId: string;
  requests: MpesaRequest[];
  simulated: boolean;
  canSend: boolean;  // the loan still has money owing
  onChange: () => Promise<void>;
}

export default function MpesaPanel({ api, loanId, requests, simulated, canSend, onChange }: Props) {
  const [form, setForm] = useState({ phone: "", amount: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function attempt(action: () => Promise<unknown>) {
    setError("");
    setBusy(true);
    try {
      await action();
      await onChange();
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const [ask, dialog] = useConfirm();

  async function send(event: FormEvent) {
    event.preventDefault();
    const sure = await ask({ title: `Ask for ${money(toCents(form.amount))}?`, action: "Yes, send it",
      message: `A payment prompt goes to ${form.phone.trim()}.` });
    if (sure === null) return;
    void attempt(async () => {
      await api.askToPay(loanId, form.phone.trim(), toCents(form.amount));
      setForm({ phone: "", amount: "" });
    });
  }

  return (
    <section className="card table-card">
      {dialog}
      <h2>M-PESA</h2>
      {simulated && <p className="success">Simulator: no money moves and no phone is contacted.</p>}
      {canSend && (
        <form onSubmit={send} className="grid">
          <label>Customer's phone<input type="tel" required minLength={9} maxLength={20} value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></label>
          <label>Amount to request (whole KSh)<input type="number" min="1" step="1" required value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} /></label>
          <div><button type="submit" className="primary" disabled={busy}>Send payment request</button></div>
        </form>
      )}
      {error && <p role="alert" className="error">{error}</p>}
      {requests.length > 0 && (
        <table>
          <thead><tr><th>When</th><th>Phone</th><th className="num">Amount</th><th>State</th><th /></tr></thead>
          <tbody>
            {requests.map((r) => (
              <tr key={r.checkout_request_id}>
                <td>{when(r.created_at)}</td>
                <td>{r.phone}</td>
                <td className="num">{money(r.amount)}</td>
                <td><span className={`status ${r.status}`}>{STATUS[r.status]}</span></td>
                <td>
                  {r.status !== "paid" && r.status !== "failed" && (
                    <>
                      <button type="button" disabled={busy} onClick={() => attempt(() => api.checkMpesa(r.checkout_request_id))}>Check</button>
                      {simulated && r.status === "waiting" && (
                        <>
                          <button type="button" disabled={busy} onClick={() => attempt(() => api.simulateMpesa(r.checkout_request_id, true))}>Customer pays</button>
                          <button type="button" disabled={busy} onClick={() => attempt(() => api.simulateMpesa(r.checkout_request_id, false))}>Customer cancels</button>
                        </>
                      )}
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

export function Reconcile({ api }: { api: Api }) {
  const [result, setResult] = useState<Reconciliation>();
  const [error, setError] = useState("");

  async function check(file: File | undefined) {
    if (!file) return;
    setError("");
    setResult(undefined);
    try {
      setResult(await api.reconcile(await file.text()));
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  const problems: [string, { reference: string; amount: number }[]][] = result ? [
    ["In the statement, not on the books", result.not_in_books],
    ["Amount differs from the books", result.amount_differs],
    ["In the statement, but reversed on the books", result.reversed],
    ["M-PESA payments on the books, not in this file", result.not_in_statement],
  ] : [];

  return (
    <section className="card">
      <h2>Check an M-PESA statement</h2>
      <label>Statement file (CSV)<input type="file" accept=".csv,text/csv" onChange={(e) => check(e.target.files?.[0])} /></label>
      <p className="hint">The file is compared and not stored. A statement for a shorter period lists older payments as missing.</p>
      {error && <p role="alert" className="error">{error}</p>}
      {result && (
        <>
          <p><strong>{result.matched} matched.</strong></p>
          {problems.filter(([, rows]) => rows.length).map(([title, rows]) => (
            <div key={title}>
              <h4>{title}</h4>
              <ul>{rows.map((row) => <li key={row.reference}>{row.reference}: {money(row.amount)}</li>)}</ul>
            </div>
          ))}
        </>
      )}
    </section>
  );
}
