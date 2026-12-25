import type { Factor } from "../api";
import { factorValue } from "../format";

interface Props {
  increases: Factor[];
  reduces: Factor[];
}

export default function Factors({ increases, reduces }: Props) {
  const largest = Math.max(...[...increases, ...reduces].map((f) => Math.abs(f.contribution)), 0);

  const list = (title: string, factors: Factor[], tone: "up" | "down") => (
    <div>
      <h4>{title}</h4>
      {factors.length === 0 && <p className="hint">None.</p>}
      <ul className="factors">
        {factors.map((factor) => (
          <li key={factor.feature}>
            <span>{factor.label}</span>
            <span className="value">{factorValue(factor)}</span>
            <span className="track" aria-hidden="true">
              <span className={`bar ${tone}`} style={{ width: `${(Math.abs(factor.contribution) / largest) * 100}%` }} />
            </span>
          </li>
        ))}
      </ul>
    </div>
  );

  return (
    <section className="card">
      <h2>Why the model scored it this way</h2>
      <p className="hint">
        A longer bar means a stronger pull on the score. Bars are not percentage points, and they describe
        the model, not the cause of any repayment problem.
      </p>
      <div className="two">
        {list("▲ Pushed risk up", increases, "up")}
        {list("▼ Pushed risk down", reduces, "down")}
      </div>
    </section>
  );
}
