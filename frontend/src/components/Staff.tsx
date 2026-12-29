import { useState, type FormEvent } from "react";
import type { Api, Role, StaffFigures } from "../api";
import { useConfirm } from "../feedback";
import { ROLE_TEXT, when } from "../format";
import { href } from "../router";
import { useLoad } from "../useLoad";
import { StackedBars } from "./Charts";

export const PERIODS: [number, string][] = [[30, "Last 30 days"], [90, "Last 90 days"], [365, "Last 12 months"], [3650, "All time"]];
export const DECISION_SERIES = [
  { key: "approve", label: "Approved", colour: "c1" }, { key: "refer", label: "Referred", colour: "c2" },
  { key: "decline", label: "Declined", colour: "c3" },
];
export const LOAN_SERIES = [
  { key: "on_track", label: "On track", colour: "c1" }, { key: "repaid", label: "Repaid", colour: "good" },
  { key: "overdue", label: "Overdue", colour: "bad" },
];
const ROLES = Object.keys(ROLE_TEXT) as Role[];
const EMPTY = { username: "", role: "officer" as Role, password: "" };

function state(person: StaffFigures) {
  if (person.removed) return ["disabled", "Deleted"];
  if (!person.active) return ["disabled", "Disabled"];
  return person.locked ? ["locked", "Locked"] : ["enabled", "Active"];
}

/** "3 of 4" says more than a percentage when the numbers are small. */
export function onTrack({ total, overdue }: StaffFigures["loans"]) {
  return total ? `${total - overdue} of ${total} (${Math.round(((total - overdue) / total) * 100)}%)` : "no loans yet";
}

function AddStaff({ api, onAdded }: { api: Api; onAdded: () => Promise<void> }) {
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function add(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api.createStaff(form.username.trim().toLowerCase(), form.role, form.password);
      setForm(EMPTY);
      await onAdded();
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <h2>Add a staff member</h2>
      <form onSubmit={add} className="grid">
        <label>Account name
          <input required minLength={3} maxLength={40} pattern="[A-Za-z0-9][A-Za-z0-9._\-]{2,39}" title="3 to 40 letters, digits, dots, dashes or underscores, without spaces"
            autoComplete="off" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} />
        </label>
        <label>Role
          <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}>
            {ROLES.map((role) => <option key={role} value={role}>{ROLE_TEXT[role]}</option>)}
          </select>
        </label>
        <label>Temporary password
          <input type="password" required minLength={12} maxLength={200} autoComplete="new-password" value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </label>
        <div><button type="submit" className="primary" disabled={busy}>Create account</button></div>
      </form>
      <p className="hint">At least 12 characters. They must choose their own password when they first sign in.</p>
      {error && <p role="alert" className="error">{error}</p>}
    </section>
  );
}

export default function Staff({ api, me }: { api: Api; me: string }) {
  const [days, setDays] = useState(90);
  const [deleted, setDeleted] = useState(false);
  const { data, error, reload } = useLoad(() => api.performance(days), `staff-${days}`);
  const [problem, setProblem] = useState("");
  const [ask, dialog] = useConfirm();
  const people = data?.people.filter((p) => deleted || !p.removed) ?? [];

  async function change(question: Parameters<typeof ask>[0], action: () => Promise<unknown>) {
    if ((await ask(question)) === null) return;
    setProblem("");
    try {
      await action();
      await reload();
    } catch (failure) {
      setProblem((failure as Error).message);
    }
  }

  const chart = (values: (p: StaffFigures) => Record<string, number>) =>
    people.map((p) => ({ name: p.username, href: href({ page: "member", id: p.username }), values: values(p) }));

  return (
    <>
      {dialog}
      <div className="page-head">
        <div><h1>Staff</h1><p className="hint">Who can sign in, as what, and what they have done</p></div>
        <label className="inline">Period
          <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {PERIODS.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
          </select>
        </label>
      </div>
      {(error || problem) && <p role="alert" className="error">{error || problem}</p>}
      <AddStaff api={api} onAdded={reload} />
      {!data ? !error && <p role="status" className="hint">Loading…</p> : (
        <>
          <section className="card table-card">
            <h2>All staff</h2>
            <label className="choice"><input type="checkbox" checked={deleted} onChange={(e) => setDeleted(e.target.checked)} /> Show deleted accounts</label>
            <table>
              <thead>
                <tr>
                  <th>Name</th><th>Role</th><th>State</th><th>Two-step</th><th>Last sign-in</th>
                  <th className="num">Customers registered</th><th className="num">Approved</th><th>Loans on track</th><th />
                </tr>
              </thead>
              <tbody>
                {people.map((person) => {
                  const [tone, text] = state(person);
                  const editable = !person.removed && person.username !== me;
                  return (
                    <tr key={person.username}>
                      <td><a href={href({ page: "member", id: person.username })}>{person.username}</a></td>
                      <td>
                        {editable ? (
                          <select aria-label={`Role of ${person.username}`} value={person.role}
                            onChange={(e) => {
                              const role = e.target.value as Role;
                              void change({ title: `Make ${person.username} ${ROLE_TEXT[role].toLowerCase()}?`, action: "Yes, change the role",
                                message: "What they may see and do changes. They are signed out and sign in again." },
                              () => api.setRole(person.username, role));
                            }}>
                            {ROLES.map((role) => <option key={role} value={role}>{ROLE_TEXT[role]}</option>)}
                          </select>
                        ) : ROLE_TEXT[person.role]}
                      </td>
                      <td><span className={`status ${tone}`}>{text}</span></td>
                      <td>{person.totp_enabled ? "On" : "Off"}</td>
                      <td>{person.last_sign_in ? when(person.last_sign_in) : "never"}</td>
                      <td className="num">{person.counts.registered_customer}</td>
                      <td className="num">{person.decisions.approve}</td>
                      <td>{onTrack(person.loans)}</td>
                      <td className="actions">
                        {editable && person.active && (
                          <button type="button" onClick={() => change({ title: `Disable ${person.username}?`, action: "Yes, disable", danger: true,
                            message: "Their sessions end at once. Only the command line can enable the account again." },
                          () => api.disableStaff(person.username))}>Disable</button>
                        )}
                        {editable && (
                          <button type="button" className="danger" onClick={() => change({ title: `Delete ${person.username}?`, action: "Yes, delete", danger: true,
                            message: "They can never sign in again and the name is not reused. Their past work stays on record under this name." },
                          () => api.removeStaff(person.username))}>Delete</button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>
          <div className="two">
            <StackedBars title="Decisions on applications" note="In the period chosen above" series={DECISION_SERIES}
              rows={chart((p) => p.decisions)} />
            <StackedBars title="How approved loans are going" note="Every loan each person approved, to date"
              series={LOAN_SERIES} rows={chart((p) => p.loans)} />
          </div>
          <StackedBars title="Work recorded" note="Every action in the period" series={[{ key: "total", label: "Actions", colour: "c1" }]}
            rows={chart((p) => ({ total: p.total_actions }))} />
          <p className="hint">
            Read the number of approvals together with how those loans repay: more approvals is not better on its own.
            Small numbers say little about a person.
          </p>
        </>
      )}
    </>
  );
}
