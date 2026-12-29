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
| Own accounts, server-side sessions | No identity provider available; sessions can be ended at once | No single sign-on yet |
| scrypt from the standard library | A recognised password hash with no extra dependency | Argon2id is the newer first choice |
| Two-step codes (TOTP) written with the standard library | Works with common authenticator apps; a stolen password is not enough | The shared secret is stored unencrypted in the database |
| Request limits in memory | No extra service to run | Each server process counts separately, and restarting resets them |
| Erasure overwrites personal fields, as database owner only | Keeps the record that a decision happened | It lifts the audit guards for one transaction; an owner could misuse that |
| Applicant notice written by the officer, plus flagged points | The person who decided gives the reason | Depends on the officer writing well |
| API keys kept for scripts | Services cannot type a password | Keys do not expire |
| Restricted database login for the API | It cannot alter or delete the audit trail, delete or rename accounts, or re-enable one. It can create accounts and change roles, for the administrator's screen | A second password to manage |
| Caddy in front | HTTPS and certificates with a few lines of configuration | One more container |
| No chart or component library | Few screens; fewer dependencies | Components are hand-made |

## Not built yet

A scorecard in place of or beside the model, single sign-on, encryption and retention rules for
applicant data, and feeding loan repayments into monitoring by themselves. See [deployment](DEPLOYMENT.md)
and [operations](OPERATIONS.md).
