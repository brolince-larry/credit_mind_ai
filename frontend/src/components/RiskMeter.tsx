import { percent } from "../format";

/** Where this probability falls, with the policy's review limit marked. */
export default function RiskMeter({ value, limit }: { value: number; limit?: number }) {
  // probabilities above 60% are rare; a 0-100 scale would squash everything that matters
  const top = Math.max(0.6, value);
  const place = (x: number) => `${Math.min(x / top, 1) * 100}%`;
  return (
    <div className="meter" role="img"
      aria-label={`${percent(value)}${limit === undefined ? "" : `, review limit ${percent(limit)}`}`}>
      <div className="meter-track">
        <span className={`meter-fill${limit !== undefined && value > limit ? " over" : ""}`} style={{ width: place(value) }} />
        {limit !== undefined && <span className="meter-limit" style={{ left: place(limit) }} />}
      </div>
      <div className="meter-scale hint">
        <span>0%</span>
        {limit !== undefined && <span style={{ position: "absolute", left: place(limit), transform: "translateX(-50%)" }}>limit {percent(limit)}</span>}
        <span>{Math.round(top * 100)}%</span>
      </div>
    </div>
  );
}
