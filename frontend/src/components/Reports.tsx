import { useState, type FormEvent } from "react";
import type { Api, PortfolioReport } from "../api";
import { money, percent } from "../format";
import { useLoad } from "../useLoad";

const monthName = (month: string) =>
  new Date(`${month}-15`).toLocaleDateString("en-KE", { month: "short", year: "2-digit" });

/** The first of 1, 2 or 5 times a power of ten that holds the largest value. */
function ceiling(value: number) {
  const base = 10 ** Math.floor(Math.log10(Math.max(value, 1)));
  return [1, 2, 5, 10].map((step) => step * base).find((step) => step >= value)!;
}

const short = (cents: number) => `KSh ${(cents / 100).toLocaleString("en-KE", { notation: "compact" })}`;

function Monthly({ months }: { months: PortfolioReport["monthly"] }) {
  const top = ceiling(Math.max(...months.flatMap((m) => [m.disbursed, m.collected])));
  // a month with more reversed than received draws no bar; the table below shows the true figure
  const bar = (value: number, series: string, name: string, month: string) => (
    <span className={`column ${series}`} style={{ height: `${Math.max(value, 0) / top * 100}%` }}
      title={`${name}, ${monthName(month)}: ${money(value)}`} />
  );
  return (
    <section className="card table-card">
      <h2>Disbursed and collected by month</h2>
      <p className="legend"><span className="key first" />Disbursed<span className="key second" />Collected</p>
      <div className="chart" aria-hidden="true">
        <div className="axis"><span>{short(top)}</span><span>{short(top / 2)}</span><span>0</span></div>
        <div className="plot">
          {months.map((m) => (
            <div key={m.month} className="group">
              <div className="pair">
                {bar(m.disbursed, "first", "Disbursed", m.month)}
                {bar(m.collected, "second", "Collected", m.month)}
              </div>
              <span className="hint">{monthName(m.month)}</span>
            </div>
          ))}
        </div>
      </div>
      <details>
        <summary>Show as a table</summary>
        <table>
          <thead><tr><th>Month</th><th className="num">Disbursed</th><th className="num">Collected</th></tr></thead>
          <tbody>
            {months.map((m) => (
              <tr key={m.month}><td>{monthName(m.month)}</td><td className="num">{money(m.disbursed)}</td><td className="num">{money(m.collected)}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  );
}

export default function Reports({ api }: { api: Api }) {
  const [period, setPeriod] = useState({ from: "", to: "" });
  const [chosen, setChosen] = useState(period);
  const { data, error } = useLoad(() => api.portfolio(chosen.from, chosen.to), `portfolio:${chosen.from}:${chosen.to}`);
  const largest = Math.max(1, ...(data?.ageing.map((a) => a.principal_outstanding) ?? []));

  function show(event: FormEvent) {
    event.preventDefault();
    setChosen(period);
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Portfolio report</h1>
          {data && <p className="hint">Money in and out from {data.from} to {data.to}. Balances and lateness as they stand on {data.as_at}.</p>}
        </div>
        <div className="no-print">
          <button type="button" onClick={() => window.print()}>Print</button>
          <a className="button" href="/v1/reports/loans.csv" download>Download loan book (CSV)</a>
        </div>
      </div>
      <div className="toolbar no-print">
        <form onSubmit={show} className="period">
          <label>From<input type="date" value={period.from} onChange={(e) => setPeriod({ ...period, from: e.target.value })} /></label>
          <label>To<input type="date" value={period.to} onChange={(e) => setPeriod({ ...period, to: e.target.value })} /></label>
          <button type="submit">Show period</button>
        </form>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {!data ? !error && <p role="status" className="hint">Loading…</p> : (
        <>
          <div className="tiles">
            <div className="card tile"><span>Disbursed</span><strong>{money(data.period.disbursed)}</strong><span className="hint">{data.period.loans_disbursed} loans</span></div>
            <div className="card tile"><span>Collected</span><strong>{money(data.period.collected)}</strong><span className="hint">after reversals</span></div>
            <div className="card tile"><span>Interest earned</span><strong>{money(data.period.interest_income)}</strong></div>
            <div className="card tile"><span>Fees earned</span><strong>{money(data.period.fee_income)}</strong></div>
          </div>
          <div className="tiles">
            <div className="card tile"><span>Principal outstanding</span><strong>{money(data.position.principal_outstanding)}</strong><span className="hint">{data.position.open} open loans</span></div>
            <div className="card tile"><span>Overdue now</span><strong>{money(data.position.arrears)}</strong><span className="hint">{data.position.in_arrears} loans in arrears</span></div>
            <div className="card tile">
              <span>Portfolio at risk</span>
              <dl className="counts">
                <dt>Any lateness</dt><dd>{percent(data.position.par1)}</dd>
                <dt>Over 30 days</dt><dd>{percent(data.position.par30)}</dd>
                <dt>Over 90 days</dt><dd>{percent(data.position.par90)}</dd>
              </dl>
            </div>
          </div>
          <Monthly months={data.monthly} />
          <div className="two">
            <section className="card">
              <h2>Principal outstanding by lateness</h2>
              <ul className="bands ageing">
                {data.ageing.map((a) => (
                  <li key={a.label}>
                    <span>{a.label}<span className="hint"> ({a.loans})</span></span>
                    <span className="track"><span className="bar" style={{ display: "block", width: `${a.principal_outstanding / largest * 100}%` }} /></span>
                    <span className="count">{money(a.principal_outstanding)}</span>
                  </li>
                ))}
              </ul>
            </section>
            <section className="card table-card">
              <h2>By product</h2>
              {data.products.length === 0 ? <p className="empty">No loans yet.</p> : (
                <table>
                  <thead><tr><th>Product</th><th className="num">Open loans</th><th className="num">Outstanding</th><th className="num">Overdue</th></tr></thead>
                  <tbody>
                    {data.products.map((p) => (
                      <tr key={p.product_name}>
                        <td>{p.product_name}</td><td className="num">{p.loans}</td>
                        <td className="num">{money(p.principal_outstanding)}</td><td className="num">{money(p.arrears)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
          </div>
        </>
      )}
    </>
  );
}
