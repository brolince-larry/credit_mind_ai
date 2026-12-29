import { useState } from "react";
import type { Api, GovernanceData } from "../api";
import { percent } from "../format";
import { href } from "../router";
import { useLoad } from "../useLoad";

const PERIODS = [[30, "Last 30 days"], [90, "Last 90 days"], [365, "Last 12 months"]] as const;
const ATTRIBUTE: Record<string, string> = { gender: "gender", age: "age" };

function Groups({ title, rows }: { title: string; rows: NonNullable<GovernanceData["audit"]>["groups"][string] }) {
  return (
    <section className="card table-card">
      <h2>{title}</h2>
      <table>
        <thead><tr><th>Group</th><th className="num">Applicants</th><th className="num">Did not repay</th><th className="num">Wrongly flagged</th><th className="num">Defaulters missed</th></tr></thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.group}>
              <td>{row.group}</td><td className="num">{row.applicants.toLocaleString()}</td><td className="num">{percent(row.default_rate)}</td>
              <td className="num">{percent(row.false_positive_rate)}</td><td className="num">{percent(row.false_negative_rate)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export default function Governance({ api }: { api: Api }) {
  const [days, setDays] = useState(90);
  const { data, error } = useLoad(() => api.governance(days), `governance:${days}`);
  const material = data?.gaps.filter((g) => g.material) ?? [];
  const share = (value: number | null) => value === null ? "–" : percent(value);

  return (
    <>
      <div className="page-head">
        <div><h1>Fairness and governance</h1><p className="hint">Who the model treats differently, and how it is being used</p></div>
        <select className="period" aria-label="Period" value={days} onChange={(e) => setDays(Number(e.target.value))}>
          {PERIODS.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
        </select>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {!data ? !error && <p role="status" className="hint">Loading…</p> : (
        <>
          {!data.audit ? (
            <p className="warning">The model's fairness audit has not been built, so nothing can be said about it.
              Run <code>python scripts/build_fairness_report.py</code> and restart the API.</p>
          ) : (
            <>
              <div className="warning">
                <strong>{material.length ? "Gaps need attention." : "No large gaps found in this test."}</strong>
                <ul>
                  {material.map((g) => (
                    <li key={`${g.attribute} ${g.measure}`}>
                      By {ATTRIBUTE[g.attribute] ?? g.attribute}, {g.measure}: {percent(g.highest.rate)} for {g.highest.group} against {percent(g.lowest.rate)} for {g.lowest.group}.
                    </li>
                  ))}
                </ul>
                A gap is listed when one group's rate is over 1.25 times another's. This is a rule of thumb, not a legal finding.
              </div>
              <p className="hint">
                Historical test on {data.audit.applicants.toLocaleString()} applications the model never learned from, flagging the riskiest {percent(data.audit.flagged_share)}.
                It is not a measure of your own customers.
              </p>
              <Groups title="By gender" rows={data.audit.groups.gender} />
              <Groups title="By age" rows={data.audit.groups.age} />
            </>
          )}
          <section className="card table-card">
            <h2>Applications here, by age</h2>
            <table>
              <thead><tr><th>Age</th><th className="num">Applications</th><th className="num">Scored high risk</th><th className="num">Approved, of those decided</th></tr></thead>
              <tbody>
                {data.by_age.map((row) => (
                  <tr key={row.band}>
                    <td>{row.band}{row.too_few && row.applications > 0 && <span className="hint"> (too few to compare)</span>}</td>
                    <td className="num">{row.applications}</td><td className="num">{share(row.high_risk_share)}</td><td className="num">{share(row.approved_share)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          <section className="card">
            <h2>How the model is governed</h2>
            <dl className="counts">
              <dt>Model in use</dt><dd className="model">{data.model_version.split("@")[0]}</dd>
              <dt>Left out of the model</dt><dd>Gender, acquaintance counts</dd>
              <dt>Still used, an open compliance question</dt><dd>Age</dd>
              <dt>Who decides</dt><dd>A loan officer, never the model</dd>
              <dt>Flagged for review, then approved</dt>
              <dd>{data.overrides.approved_anyway} of {data.overrides.flagged_and_decided}</dd>
            </dl>
            <p><a href={href({ page: "monitoring" })}>Drift and repayment outcomes →</a></p>
          </section>
        </>
      )}
    </>
  );
}
