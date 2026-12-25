# Monitoring

## What is watched

- **Input drift:** each model input, compared with the model's test applications
- **Score drift:** the spread of predicted probabilities
- **Behaviour:** share needing review, share without a score, officer decisions, and approvals made
  despite "needs review"

Drift is measured with the Population Stability Index:

| PSI | Level | Action |
|---|---|---|
| under 0.10 | stable | none |
| 0.10 to 0.25 | watch | check again soon |
| over 0.25 | investigate | find the cause before trusting scores |

These levels are a common rule of thumb, not a regulation. Below 300 applications no drift verdict is
given, because chance alone would raise alarms.

## Running it

```powershell
python scripts/build_monitoring_reference.py      # once per trained model
python scripts/monitor.py --days 30               # reads CREDITMIND_DATABASE_URL
python scripts/monitor.py --demo normal           # no database needed
python scripts/monitor.py --demo drifted
```

The report is saved to `artifacts/monitoring_report.json`. The exit code is 1 when something needs
investigating, so a scheduler can raise an alert.

## When something is flagged

1. Check for a data problem first: a changed form, a unit change, a source that stopped sending.
2. If the applicants really have changed, compare predictions with outcomes before trusting the model.
3. Retrain only with a recorded reason, then rebuild the reference and update the model card.

## What it cannot tell you

Whether the predictions are still **correct**. That needs repayment outcomes, which the system does not
collect yet. There is also no scheduler or dashboard page; run the script or schedule it yourself.
