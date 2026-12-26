import { useState } from "react";
import type { Api } from "../api";
import { money, percent } from "../format";
import { href } from "../router";
import { useLoad } from "../useLoad";
import { Reconcile } from "./Mpesa";

export const LOAN_TEXT = { active: "Up to date", in_arrears: "In arrears", closed: "Repaid" };

export default function Loans({ api, canReconcile }: { api: Api; canReconcile: boolean }) {
  const [arrears, setArrears] = useState(false);
  const { data, error } = useLoad(() => api.loans(arrears), String(arrears));
  const totals = data?.portfolio;
  const { data: waiting } = useLoad(api.pendingOffers, "offers");

  return (
    <>
      <div className="page-head"><div><h1>Loans</h1><p className="hint">Balances, arrears and offers waiting to be paid out</p></div></div>
      {error && <p role="alert" className="error">{error}</p>}
      {totals && (
        <div className="tiles">
          <div className="card tile"><span>Open loans</span><span className="figure">{totals.open}</span><span className="hint">{totals.in_arrears} in arrears</span></div>
          <div className="card tile"><span>Principal outstanding</span><strong>{money(totals.principal_outstanding)}</strong></div>
          <div className="card tile"><span>Overdue now</span><strong>{money(totals.arrears)}</strong></div>
          <div className="card tile"><span>Portfolio at risk, over 30 days</span><span className="figure">{percent(totals.par30)}</span></div>
        </div>
      )}
      {!!waiting?.length && (
        <section className="card table-card">
          <h2>Offers waiting for disbursement</h2>
          <table>
            <thead><tr><th>Applicant</th><th>Product</th><th>Offered by</th><th>Valid until</th><th className="num">Amount lent</th></tr></thead>
            <tbody>
              {waiting.map((offer) => (
                <tr key={offer.id}>
                  <td><a href={href({ page: "assessment", id: offer.assessment_id })}>{offer.application_id}</a></td>
                  <td>{offer.terms.product_name}</td><td>{offer.created_by}</td><td>{offer.expires_on}</td>
                  <td className="num">{money(offer.terms.principal)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      <div className="toolbar">
        <div className="tabs">
          <button aria-pressed={!arrears} onClick={() => setArrears(false)}>All loans</button>
          <button aria-pressed={arrears} onClick={() => setArrears(true)}>In arrears</button>
        </div>
      </div>
      {!data ? !error && <p role="status" className="hint">Loading…</p> : (
        <section className="card table-card">
          {data.loans.length === 0 ? <p className="empty">No loans to show.</p> : (
            <table>
              <thead>
                <tr><th>Applicant</th><th>Product</th><th>State</th><th className="num">Days late</th><th className="num">Overdue</th><th className="num">Still owed</th></tr>
              </thead>
              <tbody>
                {data.loans.map((loan) => (
                  <tr key={loan.id}>
                    <td><a href={href({ page: "loan", id: loan.id })}>{loan.application_id}</a></td>
                    <td>{loan.terms.product_name}</td>
                    <td><span className={`status ${loan.status}`}>{LOAN_TEXT[loan.status]}</span></td>
                    <td className="num">{loan.days_overdue}</td>
                    <td className="num">{money(loan.arrears)}</td>
                    <td className="num">{money(loan.balance)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}
      {canReconcile && <Reconcile api={api} />}
    </>
  );
}
