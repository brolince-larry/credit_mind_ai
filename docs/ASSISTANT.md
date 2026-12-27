# The assistant

Answers questions about one decision, for staff (on an assessment) and customers (the Help tab).
It explains; it cannot change anything and never decides.

## Switching it on

In `.env`, then restart the API:

| Setting | What happens |
|---|---|
| `CREDITMIND_ASSISTANT=off` | Hidden. The default. |
| `CREDITMIND_ASSISTANT=preview` | A stand-in shows the facts that would be sent. Nothing leaves the computer. |
| `CREDITMIND_ASSISTANT=gemini` and `GEMINI_API_KEY=...` | Answers from Google's Gemini (`gemini-3.8-flash`, or `3.6-flash` then `3.5-flash-lite` when it is busy). Get a key at https://aistudio.google.com |

## Before using it with real people

Under [Google's terms](https://aistudio.google.com/docs/terms), content sent on the **free tier** may be
used to improve Google's products and read by human reviewers, and personal or confidential information
must not be sent. Use the free tier with made-up data only. For real customers, turn on billing for the
Google project, and tell applicants that Google processes their questions. Users in the EEA, Switzerland
and the UK require the paid service. Check the current terms yourself; they change.

## What is sent

The question, and a fact sheet the server writes from the record. There is no search step: the record is
small enough to send whole.

- **Staff:** the decision, model estimate, policy check results (these include figures such as age and
  loan-to-income) and factor names.
- **Customers:** only what their issued decision letter says (without the officer's written explanation),
  their loan balances and next payment, and whether their ID is checked. Before a letter is issued, nothing
  about the decision.

Names, phone numbers, ID numbers, customer numbers, officers' reasons and notes are never added. Whatever
someone types into a question is sent as typed; the screen asks them not to include personal details.

## Limits and records

Each question and answer is saved (append-only, removed by erasure). 200 questions a day in total
(`CREDITMIND_ASSISTANT_DAILY`), 10 per customer. No answers once consent is withdrawn.

AI answers can be wrong. The decision letter and the loan officer are what count.
