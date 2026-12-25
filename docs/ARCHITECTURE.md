# Architecture

## Shape

One Python package (a modular monolith) with a thin FastAPI layer and a React dashboard.

```
React dashboard -> FastAPI -> AssessmentService -> ScoringService (clean, features, model)
                      |              |-----------> Policy checks
                      v              '-----------> Explanation
                  PostgreSQL (audit trail) <------- monitoring script
```

| Package | Responsibility |
|---|---|
| `data`, `features` | Loading, cleaning, feature building |
| `models` | Training, input schema, splits, calibration, metrics |
| `scoring` | One raw application to one probability |
| `explainability` | Why this applicant got this score |
| `policy`, `decision` | Lending rules, and the combined assessment |
| `governance` | Fairness measures |
| `storage`, `api` | Audit database and HTTP |
| `monitoring` | Drift and decision behaviour |

## Decisions

| Decision | Why | Cost |
|---|---|---|
| One package, not microservices | One team and one model; a network between steps adds failures and buys nothing yet | Parts scale together |
| LightGBM | Strong on tabular data with missing values | Harder to explain than a scorecard |
| Saved input schema and medians | A single live application is encoded exactly as training data was | Must be saved with every model |
| Separate calibration data | The probability shown is checked against observed default rates | Less data for training |
| Contributions from LightGBM itself | Exact tree attributions without computing a second model | They describe the model, not cause and effect |
| Policy in a file, outside the model | Lenders change rules without retraining; each result records the policy used | File needs change control |
| "Needs review", never approve or reject | A person stays accountable | Slower than automation |
| Append-only audit tables | Past results cannot be quietly edited | A database administrator can still drop triggers |
| API keys | Records who decided, with little machinery | Not enough for production; needs single sign-on |
| No chart or component library | Few screens; fewer dependencies | Components are hand-made |

## Not built yet

AI analyst assistant, scorecard comparison, containers and deployment, single sign-on, encryption and
retention rules for applicant data, and tracking real repayment outcomes.
