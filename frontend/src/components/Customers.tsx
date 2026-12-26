import { useState, type FormEvent } from "react";
import type { Api } from "../api";
import { when } from "../format";
import { href } from "../router";
import { useLoad } from "../useLoad";

export default function Customers({ api, initial = "" }: { api: Api; initial?: string }) {
  const [typed, setTyped] = useState(initial);
  const [search, setSearch] = useState(initial);
  const { data: rows, error, loading } = useLoad(() => api.findCustomers(search), search);

  function find(event: FormEvent) {
    event.preventDefault();
    setSearch(typed.trim());
  }

  return (
    <>
      <div className="page-head"><div><h1>Customers</h1><p className="hint">Find a person by name, phone or customer number</p></div></div>
      <div className="toolbar">
        <form onSubmit={find} role="search">
          <input type="search" aria-label="Name, phone or customer number" placeholder="Name, phone or number"
            maxLength={100} value={typed} onChange={(e) => setTyped(e.target.value)} />
          <button type="submit">Search</button>
        </form>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      <section className="card table-card" aria-busy={loading}>
        {!rows ? <p role="status" className="hint">{error ? "Nothing to show." : "Loading…"}</p>
          : rows.length === 0 ? <p className="empty">No customer matches.</p> : (
            <table>
              <thead><tr><th>Customer</th><th>Number</th><th>Phone</th><th className="num">Assessments</th><th className="num">Loans</th><th>Last assessed</th></tr></thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.application_id}>
                    <td><a href={href({ page: "customer", id: String(row.application_id) })}>{row.full_name ?? "No name recorded"}</a></td>
                    <td>{row.application_id}</td>
                    <td>{row.phone ? `${row.phone.slice(0, 4)}*****${row.phone.slice(-3)}` : "–"}</td>
                    <td className="num">{row.assessments}</td>
                    <td className="num">{row.loans}</td>
                    <td>{when(row.last_assessed)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
      </section>
      {rows?.length === 25 && <p className="hint">Showing 25. Search to narrow it down.</p>}
    </>
  );
}
