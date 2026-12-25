import { useState } from "react";
import type { Api } from "../api";
import { money, percent } from "../format";
import { href } from "../router";
import { useLoad } from "../useLoad";

export const LOAN_TEXT = { active: "Up to date", in_arrears: "In arrears", closed: "Repaid" };

export default function Loans({ api }: { api: Api }) {
  const [arrears, setArrears] = useState(false);
  const { data, error } = useLoad(() => api.loans(arrears), String(arrears));
  const totals = data?.portfolio;

  return (
    <>
      <div className="page-head"><h1>Loans</h1></div>
      {error && <p role="alert" className="error">{error}</p>}
      {totals && (
        <div className="tiles">
          <div className="card tile"><span>Open loans</span><span className="figure">{totals.open}</span><span className="hint">{totals.in_arrears} in arrears</span></div>
          <div className="card tile"><span>Principal outstanding</span><strong>{money(totals.principal_outstanding)}</strong></div>
          <div className="card tile"><span>Overdue now</span><strong>{money(totals.arrears)}</strong></div>
          <div className="card tile"><span>Portfolio at risk, over 30 days</span><span className="figure">{percent(totals.par30)}</span></div>
        </div>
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
                    <td>{LOAN_TEXT[loan.status]}</td>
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
    </>
  );
}
