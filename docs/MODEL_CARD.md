# Model card: `no_gender_no_social`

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
| KS | 0.377 |
| Brier score | 0.068 |
| Calibration error | 0.003 |

## Fairness

With the riskiest 10% flagged:

| Group | Wrongly flagged | Defaulters missed |
|---|---|---|
| Women | 6.6% | 70% |
| Men | 10.6% | 61% |
| Under 25 | 19.4% | 49% |
| 45 to 54 | 6.1% | 72% |
| 65 and over | 1.0% | 100% |

These gaps are material. Removing the gender column does not remove its influence: the other fields
predict gender with AUC 0.90.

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
