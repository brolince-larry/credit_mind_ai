import type { Api, OverviewData } from "../api";
import { href } from "../router";
import { useLoad } from "../useLoad";

export function RiskBands({ data }: { data: OverviewData }) {
  const bands = [
    ["Under 5%", data.under_5], ["5% to 10%", data.from_5], ["10% to 20%", data.from_10],
    ["20% and over", data.from_20], ["No score", data.no_score],
  ] as const;
  const largest = Math.max(1, ...bands.map(([, count]) => count));
  return (
    <ul className="bands">
      {bands.map(([label, count]) => (
        <li key={label}>
          <span>{label}</span>
          <span className="track" aria-hidden="true">
            <span className="bar" style={{ width: `${(count / largest) * 100}%` }} />
          </span>
          <span className="count">{count}</span>
        </li>
      ))}
    </ul>
  );
}

export default function Overview({ api, officer }: { api: Api; officer: boolean }) {
  const { data, error } = useLoad(api.overview, "overview");

  return (
    <>
      <div className="page-head">
        <div><h1>Overview</h1><p className="hint">What needs attention today</p></div>
        {officer && <a className="button primary" href={href({ page: "new" })}>Assess an application</a>}
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {!data ? !error && <p role="status" className="hint">Loading…</p> : (
        <>
          {data.open_reviews > 0 && (
            <p className="warning">
              ⚠ <a href={href({ page: "queue", view: "review" })}>{data.open_reviews} review request(s)</a> waiting for another officer.
            </p>
          )}
          <div className="tiles">
            <a className="card tile" href={href({ page: "queue" })}>
              <span className="figure">{data.awaiting}</span>
              Awaiting a decision
              <span className="hint">{data.awaiting_review} of them {data.awaiting_review === 1 ? "needs" : "need"} review</span>
            </a>
            <div className="card tile">
              <span className="figure">{data.assessed}</span>
              Applications assessed
              <span className="hint">last {data.days} days</span>
            </div>
            <div className="card tile">
              <span className="figure">{data.assessed ? `${Math.round((data.needs_review / data.assessed) * 100)}%` : "–"}</span>
              Needed review
              <span className="hint">{data.needs_review} applications</span>
            </div>
          </div>
          <div className="two">
            <section className="card">
              <h2>Model risk</h2>
              <p className="hint">Probability of default, last {data.days} days</p>
              <RiskBands data={data} />
            </section>
            <section className="card">
              <h2>Decisions</h2>
              <p className="hint">Latest decision on those applications</p>
              <dl className="counts">
                <dt>Approved</dt><dd>{data.approve}</dd>
                <dt>Declined</dt><dd>{data.decline}</dd>
                <dt>Referred</dt><dd>{data.refer}</dd>
                <dt>Not decided</dt><dd>{data.assessed - data.approve - data.decline - data.refer}</dd>
              </dl>
            </section>
          </div>
        </>
      )}
    </>
  );
}
