# Lending: offers, loans, repayments

The products and prices in `config/products.toml` are **examples**.

## The journey

1. An officer approves an assessment.
2. On that application they choose a product and enter the price or amount, term and frequency. The full cost
   is shown before anything is saved.
3. Saving the offer also checks affordability: the monthly instalment may use at most half of income left after
   essential expenses and existing loan payments. An unaffordable offer cannot be saved.
4. After the applicant accepts, a finance officer records the agreement and disbursement references. The loan and
   its repayment schedule are created.
5. Finance records payments by reference; collections records contact and promises. The **Loans** page shows arrears and portfolio at risk.

## Rules that protect the money

- Money is stored in cents and every scheduled amount is a whole shilling, so there is no rounding drift.
- Balances are never stored. They are worked out from the schedule and the payments.
- Payments, loans and ledger entries can only be added. A mistake is corrected by a reversal.
- Sending the same payment reference again does not post twice.
- Every posting is double-entry, and the database rejects one that does not balance.
- No offer or loan without an approval, with consent withdrawn, or while a review is open.
- Two people: whoever approved or offered cannot disburse, and whoever recorded a payment cannot reverse it
  ([roles](DEPLOYMENT.md#accounts)).
- A loan cannot exceed the amount assessed, and an applicant has one unrepaid loan at a time.
- Borrowers cannot be erased with `purge_data.py`, because financial records must be kept.

## Not done yet

- **Money is not paid out by the system.** Disbursements are recorded by hand. Repayments can be requested by
  [M-PESA](MPESA.md), which has not yet been tried against Safaricom.
- No amount limits above which a second approval is needed.
- Deposits are shown in the offer but not collected or recorded.
- No late fees, early-settlement discount, restructuring or write-off.
- Income and expenses are self-declared and not verified.
- Loan repayment does not yet fill in the repayment outcome used for monitoring.
- Products are changed by editing the file, with no approval screen.

## Receipts, statements and reports

All three are worked out from the schedule and payment records each time they are opened, so they cannot drift from the books.

- **Receipt**: from a payment on the loan page. It shows the balance left after that payment. A reversed payment's receipt says so.
- **Statement**: from the loan page. Every payment and reversal with a running balance, and how much of each instalment is paid.
- **Portfolio report**: money disbursed, collected and earned in a chosen period (at most 24 months); balances, lateness and portfolio at risk as they stand today.
- **Loan book CSV**: one row per loan, amounts in shillings, without names or phone numbers.

Print from the browser, or choose "Save as PDF" in the print window. The lender name and contact come from [config/notice.toml](../config/notice.toml); documents say "Example only" until you set `example = false`.

## Collections queue

Overdue loans, worked in this order, the longest overdue first within each group:

1. **Broken promise**: the promised date passed and less than the promised amount arrived between the promise and that date. Reversed payments do not count.
2. **Not contacted**: no contact or promise note since the oldest unpaid instalment fell due.
3. **Follow up**: contacted, with no promise still running.
4. **Promised**: the promised date has not passed.

A promise needs an amount and a date of today or later. Only collections officers see whole phone numbers in the queue.

An existing database needs the new column: run `python scripts/init_database.py` as its owner.
