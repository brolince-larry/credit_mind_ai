import type { Api, MonitoringData } from "../api";
import { percent } from "../format";
import { useLoad } from "../useLoad";

const STATUS = {
  stable: "Stable",
  watch: "Watch",
  investigate: "Investigate",
  not_enough_data: "Not enough data",
};

function Drift({ data, days }: { data: MonitoringData["drift"]; days: number }) {
  if (!data) {
    return <p className="hint">No reference for the model in use. Run scripts/build_monitoring_reference.py and restart the server.</p>;
  }
  const shifted = data.drift.filter((row) => row.level !== "stable");
  return (
    <>
      <p>
        <span className={`status ${data.status === "not_enough_data" ? "watch" : data.status}`}>{STATUS[data.status]}</span>{" "}
        {data.records} applications assessed in the last {days} days
      </p>
      {data.status === "not_enough_data" ? (
        <p className="hint">At least {data.needed} are needed; with fewer, chance alone would look like drift.</p>
      ) : shifted.length === 0 ? (
        <p className="hint">All {data.drift.length} measures look like the applications the model was tested on.</p>
      ) : (
        <table>
          <thead><tr><th>Measure</th><th className="num">PSI</th><th>Level</th></tr></thead>
          <tbody>
            {shifted.map((row) => (
              <tr key={row.name}><td>{row.name}</td><td className="num">{row.psi.toFixed(2)}</td><td>{STATUS[row.level]}</td></tr>
            ))}
          </tbody>
        </table>
      )}
      {data.behaviour.approved_despite_review !== undefined && (
        <p>{data.behaviour.approved_despite_review} approved although the tool asked for review.</p>
      )}
    </>
  );
}

export default function Monitoring({ api }: { api: Api }) {
  const { data, error } = useLoad(api.monitoring, "monitoring");

  return (
    <>
      <div className="page-head">
        <div><h1>Monitoring</h1><p className="hint">Whether the model still fits the people applying</p></div>
        <a className="button" href="/v1/register.csv" download>Download decision register</a>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {!data ? !error && <p role="status" className="hint">Loading…</p> : (
        <>
          <section className="card">
            <h2>Are applicants still like the ones tested?</h2>
            <Drift data={data.drift} days={data.days} />
          </section>
          <section className="card table-card">
            <h2>Were the predictions right?</h2>
            <p className="hint">
              {data.outcomes.loans} approved loans have an outcome. Refused applicants never will, so this says
              nothing about them.
            </p>
            <table>
              <thead>
                <tr><th>Model risk</th><th className="num">Loans</th><th className="num">Predicted</th><th className="num">Late or defaulted</th></tr>
              </thead>
              <tbody>
                {data.outcomes.bands.map((band) => (
                  <tr key={band.band}>
                    <td>{band.band}</td>
                    <td className="num">{band.loans}</td>
                    <td className="num">{band.predicted === null ? "–" : percent(band.predicted)}</td>
                    <td className="num">{band.loans ? percent(band.bad / band.loans) : "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="hint">
              {data.outcomes.auc === null
                ? `Not enough yet for an accuracy figure: it needs ${data.outcomes.needed_for_auc.loans} loans, ${data.outcomes.needed_for_auc.bad} of them late or defaulted.`
                : `Ranking accuracy (AUC) on these loans: ${data.outcomes.auc.toFixed(3)}.`}
            </p>
          </section>
        </>
      )}
    </>
  );
}
