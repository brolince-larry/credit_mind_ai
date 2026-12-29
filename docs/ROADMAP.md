# Road to production

Researched 25 December 2026. Legal points come from a law firm's summary, not the regulation text, and
are not legal advice. Confirm them with a lawyer.

## Regulation that may apply

**Kenya, non-deposit-taking credit providers** (Legal Notice 191 of 2026, gazetted 29 September 2026).
[CM Advocates](https://cmadvocates.com/media/blog/pdf/Kenyas_Non-Deposit_Taking_Credit_Providers_Regulations_2026.pdf)
reports that newly covered providers have until 29 March 2027 to apply. Banks and SACCOs are regulated
separately.

| Requirement, as summarised | CreditMind today |
|---|---|
| Decisions are explainable (reg. 60) | Factors are shown to the officer; nothing is written for the applicant |
| Customers are told when they deal with an AI (reg. 60) | No applicant-facing notice |
| Effective human oversight (reg. 60); the lending decision is not outsourced (reg. 31) | A named officer decides |
| Discrimination and bias risks are assessed (reg. 60) | Gender and age are measured; no sign-off or action plan |
| Express, separate, withdrawable consent for personal data (reg. 58) | Not recorded |
| Cybersecurity standards and fast incident reporting (regs. 61, 66) | No incident process or alerting |
| No decision based solely on automated processing (Data Protection Act s. 35) | Met by design; no way for an applicant to ask for review |

Elsewhere: the EU treats credit scoring as high-risk AI, with obligations now reported from
[2 December 2027](https://www.gibsondunn.com/eu-ai-act-omnibus-agreement-postponed-high-risk-deadlines-and-other-key-changes/).
US banks have [new model risk guidance](https://www.bakertilly.com/insights/updated-interagency-guidance-on-model-risk-management)
(SR 26-2).

## Compared with similar open-source projects

From the READMEs of
[credit-decision-engine](https://github.com/ilyas-elm/credit-decision-engine) and
[credit-risk-scoring](https://github.com/GrandhiPadmavathi/credit-risk-scoring). Their results use other
data, so scores cannot be compared with ours.

| They have, we do not | We have, their READMEs do not describe |
|---|---|
| Monotonic constraints (risk cannot move the wrong way as an input improves) | User accounts for loan officers |
| A simple scorecard to judge the complex model against | Recording each officer's decision and reason |
| Cut-off chosen from profit and loss | A dashboard with sign-in and a work queue |
| Reason codes written in plain language | Container deployment with HTTPS and a restricted database login |
| Confidence intervals, or validation on a later period | |
| Scoped API keys that expire | |

## Gaps, in the order proposed

### 1. Applicant rights (built; see [applicant rights](APPLICANT_RIGHTS.md), legal review still needed)
- Plain-language reasons for the applicant, and a printable decision notice
- Consent recorded with each application, and withdrawal
- Request for review, assigned to a different officer
- Data retention and erasure

### 2. A model that can be defended
- ~~Monotonic constraints, scorecard challenger, confidence intervals~~ measured; see the [model card](MODEL_CARD.md)
- Use the bureau and repayment history files already downloaded
- A written approval step before any model becomes the default

### 3. Operating it safely
- ~~Request IDs, structured logs, alerts~~ built ([operations](OPERATIONS.md)). Metrics
- ~~Scheduled encrypted backups with a tested restore~~ built. Off-server copies
- ~~Dependency vulnerability scanning in CI~~ built. Image scanning
- Expiring API keys; encrypt two-step secrets and applicant data
- More than one API process, with shared rate limits

### 4. Learning from results
- ~~Record repayment outcomes~~ built; accuracy is reported once 300 loans have one
- Run a challenger alongside the live model before switching
- Choose the review limit from real loss and profit figures

### 5. Product
- ~~Monitoring page~~ built. User administration pages
- Existing debts in the affordability checks; credit bureau connection
- ~~AI analyst assistant~~ built ([assistant](ASSISTANT.md))

## What software cannot settle

A lender's own repayment data, an approved lending policy, a legal opinion, a data protection impact
assessment and an independent security test. None of these can be written by a developer.

## Towards a full lending platform

| Stage | Contents | State |
|---|---|---|
| 1. Lending core | Products, affordability, offers, schedules, ledger, payments, arrears | Built ([details](LENDING.md)) |
| 2. Staff roles | Officer, finance, collections, auditor and admin rights; two-person rules; staff screen | Built ([roles](DEPLOYMENT.md#accounts)) |
| 3. M-PESA | Daraja sandbox: STK push, callbacks, reconciliation | Built and tested with a simulator ([details](MPESA.md)); live connection untested |
| 4. Customer portal | Phone sign-up with OTP, own loans, payments, complaints | Needs an SMS provider |
| 5. Identity and documents | Verification provider, encrypted document storage | Needs a provider and a data protection assessment |
| 6. Operations | Migrations, structured logs, backups and restore tests, dependency scanning, alerts | Built ([details](OPERATIONS.md)) |

Before any real customer: confirm with Kenyan counsel what the Central Bank and Data Protection Commissioner
rules require. Recent announcements have not been checked against the sources.

