import { useState } from "react";
import type { Api } from "../api";
import { ROLE_TEXT } from "../format";
import { useLoad } from "../useLoad";

export default function Staff({ api, me }: { api: Api; me: string }) {
  const { data, error, reload } = useLoad(api.staff, "staff");
  const [problem, setProblem] = useState("");

  async function disable(username: string) {
    if (!window.confirm(`Disable ${username} and end their sessions? Only the command line can enable them again.`)) return;
    setProblem("");
    try {
      await api.disableStaff(username);
      await reload();
    } catch (failure) {
      setProblem((failure as Error).message);
    }
  }

  return (
    <>
      <div className="page-head"><div><h1>Staff</h1><p className="hint">Who can sign in, and as what</p></div></div>
      {(error || problem) && <p role="alert" className="error">{error || problem}</p>}
      {!data ? !error && <p role="status" className="hint">Loading…</p> : (
        <section className="card table-card">
          <table>
            <thead><tr><th>Name</th><th>Role</th><th>State</th><th>Two-step sign-in</th><th /></tr></thead>
            <tbody>
              {data.map((person) => (
                <tr key={person.username}>
                  <td>{person.username}</td>
                  <td>{ROLE_TEXT[person.role]}</td>
                  <td><span className={`status ${!person.active ? "disabled" : person.locked ? "locked" : "enabled"}`}>{!person.active ? "Disabled" : person.locked ? "Locked" : "Active"}</span></td>
                  <td>{person.totp_enabled ? "On" : "Off"}</td>
                  <td>{person.active && person.username !== me && <button type="button" onClick={() => disable(person.username)}>Disable</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      <p className="hint">Accounts are created, enabled and given roles with scripts/manage_users.py.</p>
    </>
  );
}
