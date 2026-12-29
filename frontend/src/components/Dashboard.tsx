import { useState } from "react";
import type { Api, DashboardData, Kpi } from "../api";
import { DECISION_TEXT, money, percent, STATUS_TEXT } from "../format";
import { href, type Route } from "../router";
import { useLoad } from "../useLoad";
import Icon from "./Icon";

const PERIODS = [[7, "Last 7 days"], [30, "Last 30 days"], [90, "Last 90 days"], [365, "Last 12 months"]] as const;

/** Points of a line across a box; higher values sit higher. */
function points(values: (number | null)[], width: number, height: number, top: number) {
  return values.map((value, i) => value === null ? null
    : [values.length > 1 ? (i / (values.length - 1)) * width : width / 2, height - (value / top) * height] as const);
}

const path = (dots: ReturnType<typeof points>) =>
  dots.filter(Boolean).map((dot, i) => `${i ? "L" : "M"}${dot![0]} ${dot![1]}`).join(" ");

function Card({ tone, title, kpi, value, icon, target, goodUp = true }: {
  tone: string; title: string; kpi: Kpi; value: string; icon: Parameters<typeof Icon>[0]["name"]; target: Route; goodUp?: boolean;
}) {
  const line = path(points(kpi.series, 100, 28, Math.max(1, ...kpi.series)));
  return (
    <a className={`kpi ${tone}`} href={href(target)}>
      <span className="kpi-icon"><Icon name={icon} /></span>
      <span className="kpi-title">{title}</span>
      <strong>{value}</strong>
      <span className="kpi-change">
        {kpi.change === null ? "No earlier figure"
          : `${kpi.change > 0 ? "↑" : kpi.change < 0 ? "↓" : ""} ${percent(Math.abs(kpi.change))}${kpi.change === 0 ? "" : (kpi.change > 0) === goodUp ? " better" : " worse"}`}
      </span>
      <svg viewBox="0 -2 100 32" preserveAspectRatio="none" aria-hidden="true">
        <path d={`${line} L100 30 L0 30 Z`} fill="rgb(255 255 255 / .18)" />
        <path d={line} fill="none" stroke="rgb(255 255 255 / .85)" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
      </svg>
    </a>
  );
}

const monthName = (month: string) => new Date(`${month}-15`).toLocaleDateString("en-KE", { month: "short" });

function Trend({ trend }: { trend: DashboardData["trend"] }) {
  const values = trend.flatMap((p) => [p.yield, p.par30]).filter((v): v is number => v !== null);
  const top = Math.max(0.05, Math.ceil(Math.max(0, ...values) * 20) / 20); // the next 5%
  const series = [["first", "Portfolio yield", trend.map((p) => p.yield)], ["second", "Over 30 days late", trend.map((p) => p.par30)]] as const;
  const text = (value: number | null) => value === null ? "–" : percent(value);
  return (
    <section className="card trend">
      <h2>Portfolio performance</h2>
      {values.length === 0 ? <p className="empty">Nothing has been lent yet.</p> : (
        <>
          <p className="legend"><span className="key first" />Portfolio yield<span className="key second" />Over 30 days late</p>
          <div className="chart">
            <div className="axis lines"><span>{percent(top)}</span><span>{percent(top / 2)}</span><span>0%</span></div>
            <div className="plot-lines">
              {/* placed by percentage, so dots stay round at any width */}
              <svg width="100%" height="180" role="img" aria-label="Portfolio yield and late share by month">
                {[0, 90, 180].map((y) => <line key={y} x1="0" x2="100%" y1={y} y2={y} className="rule" />)}
                {series.map(([name, label, data]) => {
                  const dots = points(data, 100, 180, top);
                  return (
                    <g key={name} className={name}>
                      {dots.map((dot, i) => {
                        const next = dots[i + 1];
                        return dot && next && <line key={i} className="join" x1={`${dot[0]}%`} y1={dot[1]} x2={`${next[0]}%`} y2={next[1]} />;
                      })}
                      {dots.map((dot, i) => dot && (
                        <circle key={i} cx={`${dot[0]}%`} cy={dot[1]} r="4"><title>{`${label}, ${monthName(trend[i].month)}: ${text(data[i])}`}</title></circle>
                      ))}
                    </g>
                  );
                })}
              </svg>
              <div className="months">{trend.map((p) => <span key={p.month}>{monthName(p.month)}</span>)}</div>
            </div>
          </div>
          <details>
            <summary>Show as a table</summary>
            <table>
              <thead><tr><th>Month</th><th className="num">Yield, a year</th><th className="num">Over 30 days late</th></tr></thead>
              <tbody>{trend.map((p) => <tr key={p.month}><td>{p.month}</td><td className="num">{text(p.yield)}</td><td className="num">{text(p.par30)}</td></tr>)}</tbody>
            </table>
          </details>
        </>
      )}
    </section>
  );
}

function Risk({ risk }: { risk: DashboardData["risk"] }) {
  const parts = [["low", "Low risk", "under 10%"], ["medium", "Medium risk", "10% to 20%"], ["high", "High risk", "20% and over"]] as const;
  const total = risk.low + risk.medium + risk.high;
  let before = 0;
  return (
    <section className="card">
      <h2>Risk distribution</h2>
      {total === 0 ? <p className="empty">No scored applications in this period.</p> : (
        <div className="risk">
          <svg viewBox="0 0 42 42" className="donut" role="img" aria-label={`${percent(risk.high / total)} high risk`}>
            {parts.map(([key]) => {
              const share = (risk[key] / total) * 100;
              const offset = 25 - before;
              before += share;
              // a small gap between segments, unless one fills the ring
              return share > 0 && <circle key={key} className={key} cx="21" cy="21" r="15.915" strokeDasharray={`${share === 100 ? 100 : Math.max(share - 0.8, 0.2)} ${share === 100 ? 0 : 100 - Math.max(share - 0.8, 0.2)}`} strokeDashoffset={offset} />;
            })}
            <text x="21" y="21" className="donut-figure">{percent(risk.high / total)}</text>
            <text x="21" y="26" className="donut-label">High risk</text>
          </svg>
          <ul>
            {parts.map(([key, label, range]) => (
              <li key={key}><span className={`dot ${key}`} />{label}<span className="hint">{range}</span><strong>{percent(risk[key] / total)}</strong></li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

export default function Dashboard({ api, name, officer }: { api: Api; name: string; officer: boolean }) {
  const [days, setDays] = useState(30);
  const { data, error } = useLoad(() => api.dashboard(days), `dashboard:${days}`);
  const { data: waiting } = useLoad(api.overview, "overview");
  const largest = Math.max(0.0001, ...(data?.factors.map((f) => f.contribution) ?? []));
  const top = data?.factors[0];

  return (
    <>
      <div className="page-head">
        <div><h1>Dashboard</h1><p className="hint">
          Welcome back, {name}.
          {waiting && <> <a href={href({ page: "queue" })}>{waiting.awaiting} awaiting a decision</a>, {waiting.awaiting_review} of them for review.</>}
        </p></div>
        <select className="period" aria-label="Period" value={days} onChange={(e) => setDays(Number(e.target.value))}>
          {PERIODS.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
        </select>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {!!waiting?.open_reviews && (
        <p className="warning">⚠ <a href={href({ page: "queue", view: "review" })}>{waiting.open_reviews} review request(s)</a> waiting for another officer.</p>
      )}
      {!data ? !error && <p role="status" className="hint">Loading…</p> : (
        <>
          <div className="kpis">
            <Card tone="blue" title="Applications" icon="customers" kpi={data.kpis.applications} value={data.kpis.applications.value.toLocaleString()} target={{ page: "queue" }} />
            <Card tone="green" title="Approved" icon="check" kpi={data.kpis.approved} value={data.kpis.approved.value.toLocaleString()} target={{ page: "queue" }} />
            <Card tone="purple" title="Amount disbursed" icon="loans" kpi={data.kpis.disbursed} value={money(data.kpis.disbursed.value)} target={{ page: "reports" }} />
            <Card tone="orange" title="Loans in arrears" icon="collections" kpi={data.kpis.at_risk} value={data.kpis.at_risk.value.toLocaleString()} target={{ page: "collections" }} goodUp={false} />
          </div>
          <div className="board">
            <Trend trend={data.trend} />
            <Risk risk={data.risk} />
            <div>
            <section className="card">
              <h2>System</h2>
              <dl className="counts">
                <dt>API and database</dt><dd className="ok">Responding</dd>
                <dt>M-PESA</dt><dd>{{ on: "On", simulator: "Simulator", off: "Off" }[data.system.mpesa]}</dd>
              </dl>
              <p className="hint model">Model {data.system.model_version.split("@")[0]}</p>
              <p><a href={href({ page: "monitoring" })}>Model monitoring →</a></p>
            </section>
              <section className="card fairness">
                <h2>Fairness check</h2>
                {data.fairness_gaps === null ? <p>The audit has not been built.</p>
                  : data.fairness_gaps ? <p><span className="status needs_review">Gaps need attention</span></p>
                  : <p><span className="status enabled">No large gaps in the test</span></p>}
                <p><a href={href({ page: "governance" })}>View details →</a></p>
              </section>
            </div>
          </div>
          <div className="board lower">
            <section className="card table-card recent">
              <h2>Recent applications</h2>
              {data.recent.length === 0 ? <p className="empty">None in this period.</p> : (
                <table>
                  <thead><tr><th>Applicant</th><th className="num">Amount</th><th className="num">Risk</th><th>Status</th><th /></tr></thead>
                  <tbody>
                    {data.recent.map((row) => (
                      <tr key={row.id}>
                        <td>{row.full_name ?? row.application_id}</td>
                        <td className="num">{row.amount === null ? "–" : `KSh ${Math.round(row.amount).toLocaleString("en-KE")}`}</td>
                        <td className="num">{row.probability === null ? "–" : percent(row.probability)}</td>
                        <td>{row.decision
                          ? <span className={`status ${row.decision}`}>{DECISION_TEXT[row.decision]}</span>
                          : <span className={`status ${row.status}`}>{STATUS_TEXT[row.status]}</span>}</td>
                        <td><a href={href({ page: "assessment", id: row.id })}>Review</a></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
            <section className="card">
              <h2>Key risk factors</h2>
              {!top ? <p className="empty">Nothing explained in this period.</p> : (
                <>
                  <ul className="factor-bars">
                    {data.factors.map((f) => (
                      <li key={f.label}>
                        <span>{f.label}</span>
                        <span className="track"><span className="bar" style={{ width: `${(f.contribution / largest) * 100}%` }} /></span>
                        <span className="count">{f.contribution.toFixed(2)}</span>
                      </li>
                    ))}
                  </ul>
                  <p className="insight"><strong>Top factor:</strong> {top.label} raised risk in {percent(top.share)} of applications.</p>
                </>
              )}
            </section>
            <section className="card quick">
              <h2>Quick actions</h2>
              {officer && <a className="button blue" href={href({ page: "new" })}><Icon name="new" />New application</a>}
              <a className="button green" href={href({ page: "customers" })}><Icon name="customers" />Check a customer</a>
              <a className="button purple" href={href({ page: "reports" })}><Icon name="reports" />View reports</a>
              <a className="button" href={href({ page: "collections" })}><Icon name="collections" />Work collections</a>
            </section>
          </div>
        </>
      )}
    </>
  );
}
