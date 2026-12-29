// Two small charts drawn in HTML. Every value is also written out, so colour is never the only clue.

export interface Series { key: string; label: string; colour: string }
export interface Row { name: string; href?: string; values: Record<string, number> }

/** One horizontal bar per row, split into parts. All rows share one scale. */
export function StackedBars({ title, note, series, rows }: { title: string; note?: string; series: Series[]; rows: Row[] }) {
  const total = (row: Row) => series.reduce((sum, s) => sum + (row.values[s.key] ?? 0), 0);
  const most = Math.max(1, ...rows.map(total));
  const shown = rows.filter((row) => total(row) > 0);
  const summary = (row: Row) => series.map((s) => `${row.values[s.key] ?? 0} ${s.label.toLowerCase()}`).join(", ");

  return (
    <section className="card stacked">
      <h2>{title}</h2>
      {note && <p className="hint">{note}</p>}
      {shown.length === 0 ? <p className="empty">Nothing to show yet.</p> : (
        <>
          <p className="legend">
            {series.map((s) => <span key={s.key}><span className={`key ${s.colour}`} aria-hidden="true" />{s.label}</span>)}
          </p>
          <ul>
            {shown.map((row) => (
              <li key={row.name}>
                <span className="name">{row.href ? <a href={row.href}>{row.name}</a> : row.name}</span>
                <span className="track" role="img" aria-label={`${row.name}: ${summary(row)}`}>
                  {series.map((s) => !!row.values[s.key] && (
                    <span key={s.key} className={`part ${s.colour}`} title={`${s.label}: ${row.values[s.key]}`}
                      style={{ width: `${(row.values[s.key] / most) * 100}%` }}>{row.values[s.key]}</span>
                  ))}
                </span>
                <strong className="count">{total(row)}</strong>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

const monthName = (month: string) => new Date(`${month}-01T00:00:00`).toLocaleDateString(undefined, { month: "short", year: "2-digit" });

/** Upright bars over months. */
export function MonthBars({ title, months }: { title: string; months: { month: string; actions: number }[] }) {
  const most = Math.max(1, ...months.map((m) => m.actions));
  return (
    <section className="card">
      <h2>{title}</h2>
      <ol className="monthbars">
        {months.map((m) => (
          <li key={m.month} title={`${monthName(m.month)}: ${m.actions}`}>
            <span className="value">{m.actions}</span>
            <span className="well" aria-hidden="true"><span className="column" style={{ height: `${(m.actions / most) * 100}%` }} /></span>
            <span className="hint">{monthName(m.month)}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
