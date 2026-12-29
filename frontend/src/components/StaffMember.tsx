import { useState } from "react";
import type { Api, StaffRecord } from "../api";
import { ROLE_TEXT, when } from "../format";
import { href } from "../router";
import { useLoad } from "../useLoad";
import { MonthBars, StackedBars } from "./Charts";
import { DECISION_SERIES, LOAN_SERIES, onTrack, PERIODS } from "./Staff";

const TILES: [keyof StaffRecord["counts"], string][] = [
  ["registered_customer", "Customers registered"], ["assessed", "Applications assessed"], ["checked_id", "ID checks"],
  ["made_offer", "Offers made"], ["opened_loan", "Loans paid out"], ["recorded_payment", "Payments recorded"],
  ["reversed_payment", "Payments reversed"], ["added_note", "Collection notes"],
];

export function describe({ action, detail }: StaffRecord["history"][number]): string {
  switch (action) {
    case "assessed": return "Assessed an application";
    case "decided": return `Decided: ${detail}`;
    case "registered_customer": return "Registered the customer";
    case "checked_id": return `Checked ID: ${detail}`;
    case "made_offer": return "Made a loan offer";
    case "opened_loan": return "Paid out a loan";
    case "recorded_payment": return `Recorded payment ${detail}`;
    case "reversed_payment": return "Reversed a payment";
    case "added_note": return `Added a ${detail} note`;
    case "asked_phone_change": return "Asked to change a phone number";
    case "answered_phone_change": return `Phone change ${detail}`;
    default: return action;
  }
}

export default function StaffMember({ api, id }: { api: Api; id: string }) {
  const [days, setDays] = useState(90);
  const { data: person, error } = useLoad(() => api.staffRecord(id, days), `member:${id}:${days}`);

  return (
    <>
      <p className="crumb"><a href={href({ page: "staff" })}>← All staff</a></p>
      <div className="page-head">
        <div>
          <h1>{id}</h1>
          {person && (
            <p className="hint">
              {ROLE_TEXT[person.role]}{person.removed ? ", deleted" : person.active ? "" : ", disabled"} · last sign-in{" "}
              {person.last_sign_in ? when(person.last_sign_in) : "never"}
            </p>
          )}
        </div>
        <label className="inline">Period
          <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {PERIODS.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
          </select>
        </label>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {!person ? !error && <p role="status" className="hint">Loading…</p> : (
        <>
          <div className="tiles">
            {TILES.map(([key, label]) => (
              <section key={key} className="card tile"><span>{label}</span><strong>{person.counts[key]}</strong></section>
            ))}
            <section className="card tile"><span>Approved loans on track</span><strong>{onTrack(person.loans)}</strong></section>
          </div>
          <div className="two">
            <MonthBars title="Actions each month" months={person.monthly} />
            <div>
              <StackedBars title="Decisions" series={DECISION_SERIES} rows={[{ name: "In the period", values: person.decisions }]} />
              <StackedBars title="Approved loans, to date" series={LOAN_SERIES} rows={[{ name: "All time", values: person.loans }]} />
            </div>
          </div>
          <section className="card table-card">
            <h2>Track record</h2>
            {person.history_total > person.history.length && (
              <p className="hint">The newest {person.history.length} of {person.history_total}. Choose a shorter period to narrow it.</p>
            )}
            {person.history.length === 0 ? <p className="empty">Nothing recorded in this period.</p> : (
              <table>
                <thead><tr><th>When</th><th>What</th><th>Customer number</th></tr></thead>
                <tbody>
                  {person.history.map((row, index) => (
                    <tr key={index}><td>{when(row.at)}</td><td>{describe(row)}</td><td>{row.application_id}</td></tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </>
      )}
    </>
  );
}
