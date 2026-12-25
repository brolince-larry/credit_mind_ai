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

## In the dashboard

The **Monitoring** page shows the same drift report for the last 30 days, and compares predictions with
recorded repayment outcomes. Record an outcome on an approved application's page. **Download decision
register** gives auditors a CSV of who assessed and decided what, without applicant data.

## What it cannot tell you

Whether predictions are **correct** for applicants who were refused: they never have an outcome. For
approved loans, an accuracy figure appears only after 300 outcomes, 30 of them late or defaulted.
There is no scheduler or alerting; check the page or schedule the script.
