# CreditMind AI

[![CI](https://github.com/brolince-larry/credit_mind_ai/actions/workflows/ci.yml/badge.svg)](https://github.com/brolince-larry/credit_mind_ai/actions/workflows/ci.yml)

Explainable credit-risk assessment and decision support. It estimates the probability that a loan
applicant will default, shows why, checks the application against a lending policy, and records the
loan officer's decision. **It never approves or rejects anyone.**

> **Not for real lending decisions.** The model is trained on a public research dataset, the policy
> limits are invented examples, and no legal or fairness review has been done. See the
> [model card](docs/MODEL_CARD.md).

## What it does

- Scores an application with a calibrated LightGBM model (test AUC 0.753), constrained so that more income never raises risk
- Lists the factors that raised and lowered that applicant's risk
- Runs policy checks from [config/lending_policy.toml](config/lending_policy.toml)
- Signs users in with named accounts and two roles (officer, auditor)
- Records consent, issues applicant notices and routes review requests to another officer ([applicant rights](docs/APPLICANT_RIGHTS.md))
- Keeps an append-only audit trail of assessments and decisions in PostgreSQL
- Records repayment outcomes, exports a decision register, and shows a monitoring page
- Makes loan offers with an affordability check, then tracks repayments, arrears and a double-entry ledger
  ([how it works](docs/LENDING.md))
- Requests repayments by M-PESA and checks them against the statement ([setup](docs/MPESA.md); simulator included)
- Finds a customer by name, phone or number and shows their applications, loans and payments
- Holds a loan back until a staff ID check is recorded ([identity checks](docs/IDENTITY.md))
- Answers questions about a decision from a fact sheet, with Google Gemini or an offline preview ([assistant](docs/ASSISTANT.md))
- Gives customers a phone web app: offers, loans, history and paying by M-PESA ([customer app](docs/CUSTOMER_APP.md))
- Lists payments, and shows how the model's errors differ by gender and age
- Keeps a collections queue: overdue loans in the order to call them, with promises kept or broken
- Prints payment receipts and loan statements, and reports on the portfolio with a CSV export
- Reports drift in incoming applications ([monitoring](docs/MONITORING.md))

## Requirements

Python 3.13, Node 22, PostgreSQL 17, and the
[Home Credit Default Risk](https://www.kaggle.com/competitions/home-credit-default-risk) files in
`data/raw/`. The data is not part of this repository; download it yourself and follow its terms.

## Setup (PowerShell, from the project root)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

python scripts/build_clean_dataset.py
python scripts/build_features.py
python scripts/train_calibrated.py            # trains and saves the models
python scripts/build_monitoring_reference.py
python scripts/build_fairness_report.py       # figures for the fairness page
python scripts/evaluate_challengers.py         # optional: compare with other models
```

## Run

Terminal 1, the API (interactive docs at http://127.0.0.1:8000/docs):

```powershell
python scripts/dev_database.py start          # local database with no password; test data only
$env:CREDITMIND_DATABASE_URL = "postgresql://postgres@127.0.0.1:55432/creditmind"
$env:CREDITMIND_COOKIE_SECURE = "false"       # local development is plain http
python scripts/manage_users.py add yourname   # once; asks for a password
python -m uvicorn creditmind.api.app:create_default_app --factory --app-dir src --no-access-log
```

Terminal 2, the dashboard (http://127.0.0.1:5173):

```powershell
cd frontend
npm ci
npm run dev
```

To run it in containers with HTTPS instead, see [deployment](docs/DEPLOYMENT.md).

## Test

```powershell
python -m pytest                              # no dataset needed
$env:CREDITMIND_TEST_DATABASE_URL = "postgresql://postgres@127.0.0.1:55432/creditmind_test"
python -m pytest                              # includes the database tests
cd frontend; npm test; npm run build
```

With the API running, set `CREDITMIND_USER` and `CREDITMIND_PASSWORD`, then run
`python scripts/make_example_request.py 100002` and `python scripts/smoke_test_api.py`.

## Settings

| Environment variable | Purpose |
|---|---|
| `CREDITMIND_API_KEY` | One key for scripts (user `local-dev`); people sign in with accounts |
| `CREDITMIND_API_KEYS` | Named keys for services: `scoring:key1,batch:key2` |
| `CREDITMIND_COOKIE_SECURE` | `false` only for local development over http |
| `CREDITMIND_DOCS` | `off` hides the interactive API docs |
| `CREDITMIND_DATABASE_URL` | Audit database; without it, assessments are refused |
| `CREDITMIND_MODEL_DIR` | Use a different trained model |
| `CREDITMIND_POLICY` | Use a different policy file |
| `CREDITMIND_NOTICE` | Use different notice settings |

## Documentation

- [Architecture and the reasons behind it](docs/ARCHITECTURE.md)
- [Model card: performance, fairness, limits](docs/MODEL_CARD.md)
- [Monitoring](docs/MONITORING.md)
- [Operations: migrations, backups, alerts and logs](docs/OPERATIONS.md)
- [Using your own PostgreSQL on Windows](docs/REAL_DATABASE.md)
- [Contributing](CONTRIBUTING.md) and [security](SECURITY.md)
