# Model card: `no_gender_no_social_monotonic`

## Purpose

Estimates the probability that a loan applicant has payment difficulties, to help a loan officer
prioritise and review. **Not approved for real lending decisions.**

## Data

Home Credit Default Risk application table (about 307,500 applications, about 8% defaults), split
60% training, 10% early stopping, 15% calibration, 15% testing. It is a historical sample from one
lender, and only contains loans that were granted, so it says nothing certain about refused applicants.

## Inputs deliberately left out

- Gender
- The four counts about the applicant's acquaintances

**Age is still used.** Whether it may be is an open compliance question.

## Performance on test data

| Measure | Value |
|---|---|
| AUC | 0.753 |
| KS | 0.376 |
| Brier score | 0.068 |
| Calibration error | 0.004 |

## Fairness

With the riskiest 10% flagged:

| Group | Wrongly flagged | Defaulters missed |
|---|---|---|
| Women | 6.7% | 71% |
| Men | 10.6% | 62% |
| Under 25 | 20.2% | 53% |
| 45 to 54 | 6.0% | 73% |
| 65 and over | 0.9% | 100% |

These gaps are material. Removing the gender column does not remove its influence: the other fields
predict gender with AUC 0.90.

## Constraints on behaviour

Improving one thing about an applicant should not make them look riskier. The model is therefore not
allowed to raise risk when an external score, income or length of employment goes up. **Age and the
other inputs are not constrained.** In 5,000 test applicants:

| Single change | Scored riskier now | By the earlier unconstrained model |
|---|---|---|
| External score 2 higher by 0.1 | 0% | 3% |
| Income 20% higher | 0% | 29% |
| Two more years in the job | 0% | 6% |

## Compared against

| Model | AUC (95% range) | Difference from model in use |
|---|---|---|
| In use | 0.753 (0.745 to 0.761) | |
| Unconstrained (`no_gender_no_social`, used before) | 0.753 (0.744 to 0.761) | no real difference |
| Points scorecard, 19 inputs | 0.738 (0.730 to 0.746) | about 0.015 lower |

The constraints cost some calibration (error 0.0041 against 0.0034) and, among under-25s, more defaulters
are missed (53% against 49%). The scorecard is easier to explain but flags far more under-25s (35%).
Reproduce with `python scripts/evaluate_challengers.py`.

## Alternative considered: also removing age

AUC 0.750. Risk no longer changes with age for otherwise identical applications, but more under-25s are
flagged (31% against 24%), and other fields still partly predict age (R2 0.72).

## Known limitations

- External credit scores matter most. With all of them removed, about a third of applicants look
  *safer*, so the policy asks for review when fewer than two are present.
- The explanation describes how the model behaved, not what caused a default.
- Only a narrow slice of the dataset is used (the application table, not bureau or payment history).
- No validation on a later time period and no independent review.

## Reproduce

`python scripts/train_calibrated.py` writes these figures to `artifacts/`.
