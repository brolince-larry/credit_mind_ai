import type { ReactNode } from "react";
import type { Api, Heading } from "../api";
import { money, when } from "../format";
import { href, type Route } from "../router";
import { useLoad } from "../useLoad";
import { LOAN_TEXT } from "./Loans";

// Paper for the customer. "Print" also saves it as a PDF from the browser's print window.
function Page({ back, error, ready, children }: { back: Route; error: string; ready: boolean; children: ReactNode }) {
  return (
    <>
      <div className="toolbar no-print">
        <a href={href(back)}>← Back</a>
        {ready && <button type="button" onClick={() => window.print()}>Print or save as PDF</button>}
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {!ready ? !error && <p role="status" className="hint">Loading…</p> : <article className="notice doc">{children}</article>}
    </>
  );
}

function Letterhead({ of, title }: { of: Heading; title: string }) {
  return (
    <header>
      {of.example && <p><strong>Example only: the lender's details have not been set up.</strong></p>}
      <p className="lender">{of.lender}</p>
      <h1>{title}</h1>
      <p>{of.customer_name ?? "Customer"} · Customer number {of.application_id}<br />Issued {of.issued_on}</p>
    </header>
  );
}

const Contact = ({ of }: { of: Heading }) => <p className="fine">Questions about this document: {of.contact}</p>;

export function Receipt({ api, id }: { api: Api; id: string }) {
  const { data, error } = useLoad(() => api.receipt(id), `receipt:${id}`);
  return (
    <Page back={data ? { page: "loan", id: data.loan_id } : { page: "loans" }} error={error} ready={!!data}>
      {data && (
        <>
          <Letterhead of={data} title={`Payment receipt ${data.number}`} />
          {data.reversed && <p className="void"><strong>REVERSED. This payment no longer counts.</strong></p>}
          <dl className="counts">
            <dt>Amount received</dt><dd>{money(data.amount)}</dd>
            <dt>Received on</dt><dd>{when(data.received_at)}</dd>
            <dt>Payment reference</dt><dd>{data.reference}</dd>
            <dt>Method</dt><dd>{data.method}</dd>
            <dt>Received by</dt><dd>{data.received_by}</dd>
            <dt>Loan</dt><dd>{data.product_name}</dd>
            <dt>Still owed after this payment</dt><dd>{money(data.balance_after)}</dd>
          </dl>
          <Contact of={data} />
        </>
      )}
    </Page>
  );
}

export function Statement({ api, id }: { api: Api; id: string }) {
  const { data, error } = useLoad(() => api.statement(id), `statement:${id}`);
  return (
    <Page back={{ page: "loan", id }} error={error} ready={!!data}>
      {data && (
        <>
          <Letterhead of={data} title="Loan statement" />
          <dl className="counts">
            <dt>Loan</dt><dd>{data.product_name}, agreement {data.agreement_reference}</dd>
            <dt>Disbursed on</dt><dd>{data.disbursed_on}</dd>
            <dt>Amount lent</dt><dd>{money(data.principal)}</dd>
            <dt>Interest</dt><dd>{money(data.interest)}</dd>
            <dt>Fees</dt><dd>{money(data.fee)}</dd>
            <dt>Total to repay</dt><dd>{money(data.total_repayable)}</dd>
            <dt>Paid</dt><dd>{money(data.paid)}</dd>
            <dt>Still owed</dt><dd>{money(data.balance)}</dd>
            <dt>Overdue</dt><dd>{money(data.arrears)}{data.days_overdue ? ` (${data.days_overdue} days)` : ""}</dd>
            <dt>State</dt><dd>{LOAN_TEXT[data.status]}</dd>
          </dl>
          <h2>Payments</h2>
          {data.payments.length === 0 ? <p>Nothing received yet.</p> : (
            <table>
              <thead><tr><th>Date</th><th>Details</th><th className="num">Amount</th><th className="num">Still owed</th></tr></thead>
              <tbody>
                {data.payments.map((p, index) => (
                  <tr key={index}>
                    <td>{p.date}</td>
                    <td>{p.reversal ? `Reversal: ${p.reason}` : `${p.reference}${p.reversed ? " (reversed)" : ""}`}</td>
                    <td className="num">{money(p.amount)}</td>
                    <td className="num">{money(p.balance)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <h2>Instalments</h2>
          <table>
            <thead><tr><th>No.</th><th>Due</th><th className="num">Instalment</th><th className="num">Paid</th></tr></thead>
            <tbody>
              {data.instalments.map((row) => (
                <tr key={row.number}>
                  <td>{row.number}</td><td>{row.due}</td>
                  <td className="num">{money(row.amount)}</td><td className="num">{money(row.paid)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Contact of={data} />
        </>
      )}
    </Page>
  );
}
