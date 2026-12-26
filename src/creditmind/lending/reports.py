"""Receipts, loan statements and portfolio figures, worked out from the records each time."""
from datetime import date, datetime

from creditmind.lending import book

AGEING = [("Not late", 0, 0), ("1 to 30 days", 1, 30), ("31 to 60 days", 31, 60),
          ("61 to 90 days", 61, 90), ("Over 90 days", 91, None)]
MAX_MONTHS = 24


def day_of(moment: datetime) -> date:
    """The calendar day of a payment in the server's time zone."""
    return moment.astimezone().date()


def _total(loan: dict) -> int:
    return sum(row["amount"] for row in loan["schedule"])


def _method(payment: dict) -> str:
    return "M-PESA" if payment.get("mpesa_checkout_id") else "Recorded by staff"


def statement(loan: dict) -> dict:
    """What was lent, every payment and reversal with the balance after it, and each instalment."""
    total = _total(loan)
    paid, lines = 0, []
    for payment in loan["payments"]:  # oldest first
        paid += payment["amount"]
        lines.append({"date": day_of(payment["created_at"]), "amount": payment["amount"], "balance": total - paid,
                      "reference": payment["reference"], "reversal": bool(payment["reverses"]),
                      "reversed": payment["reversed"], "reason": payment["reason"]})
    left, instalments = paid, []
    for row in loan["schedule"]:
        covered = min(left, row["amount"])
        left -= covered
        instalments.append({"number": row["number"], "due": row["due"], "amount": row["amount"], "paid": covered})
    return {
        "loan_id": loan["id"], "application_id": loan["application_id"],
        "product_name": loan["terms"]["product_name"], "agreement_reference": loan["agreement_reference"],
        "disbursed_on": loan["disbursed_on"],
        "principal": loan["principal"], "interest": sum(row["interest"] for row in loan["schedule"]),
        "fee": sum(row["fee"] for row in loan["schedule"]), "total_repayable": total,
        "paid": loan["paid"], "balance": loan["balance"], "arrears": loan["arrears"],
        "days_overdue": loan["days_overdue"], "status": loan["status"],
        "payments": lines, "instalments": instalments,
    }


def receipt(loan: dict, payment_id) -> dict | None:
    """For one payment received. None if it is not a payment on this loan, or is itself a reversal."""
    paid = 0
    for payment in loan["payments"]:
        paid += payment["amount"]
        if payment["id"] != payment_id:
            continue
        if payment["reverses"]:
            return None
        return {
            "number": payment["id"].hex[:12].upper(), "payment_id": payment["id"], "loan_id": loan["id"],
            "application_id": loan["application_id"], "product_name": loan["terms"]["product_name"],
            "received_at": payment["created_at"], "amount": payment["amount"], "reference": payment["reference"],
            "method": _method(payment), "received_by": payment["recorded_by"],
            "balance_after": _total(loan) - paid, "reversed": payment["reversed"],
        }
    return None


def _months(start: date, end: date) -> list[str]:
    count = (end.year - start.year) * 12 + end.month - start.month
    return [f"{start.year + (start.month - 1 + i) // 12}-{(start.month - 1 + i) % 12 + 1:02d}"
            for i in range(count + 1)]


def default_period(today: date) -> tuple[date, date]:
    """This month and the five before it."""
    year, month = divmod(today.year * 12 + today.month - 1 - 5, 12)
    return date(year, month + 1, 1), today


def check_period(start: date, end: date) -> None:
    if start > end:
        raise ValueError("The start date is after the end date.")
    if (end.year - start.year) * 12 + end.month - start.month >= MAX_MONTHS:
        raise ValueError(f"Choose a period of at most {MAX_MONTHS} months.")


def portfolio_report(loans: list[dict], payments: list[dict], income: list[dict], start: date, end: date,
                     today: date) -> dict:
    """`loans` carry their state; `income` are ledger entries of the income accounts.

    Money in and out is for the period. Balances and lateness are as they stand today.
    """
    check_period(start, end)
    monthly = {month: {"month": month, "disbursed": 0, "collected": 0} for month in _months(start, end)}
    disbursed, products, collected = [], {}, 0
    for loan in loans:
        product = products.setdefault(loan["terms"]["product_name"], {
            "product_name": loan["terms"]["product_name"], "loans": 0, "principal_outstanding": 0, "arrears": 0})
        if loan["status"] != "closed":
            product["loans"] += 1
            product["principal_outstanding"] += loan["principal_outstanding"]
            product["arrears"] += loan["arrears"]
        if start <= loan["disbursed_on"] <= end:
            disbursed.append(loan)
            monthly[f"{loan['disbursed_on']:%Y-%m}"]["disbursed"] += loan["principal"]
    for payment in payments:  # a reversal is a negative amount on the day it was made
        day = day_of(payment["created_at"])
        if start <= day <= end:
            collected += payment["amount"]
            monthly[f"{day:%Y-%m}"]["collected"] += payment["amount"]
    earned = {"interest_income": 0, "fee_income": 0}
    for entry in income:
        if start <= day_of(entry["created_at"]) <= end:
            earned[entry["account"]] -= entry["amount"]  # income is a credit, stored negative

    open_loans = [loan for loan in loans if loan["status"] != "closed"]
    out = sum(loan["principal_outstanding"] for loan in open_loans)

    def late_share(days: int) -> float:
        return sum(x["principal_outstanding"] for x in open_loans if x["days_overdue"] > days) / out if out else 0.0

    ageing = []
    for label, low, high in AGEING:
        inside = [x for x in open_loans if x["days_overdue"] >= low and (high is None or x["days_overdue"] <= high)]
        ageing.append({"label": label, "loans": len(inside),
                       "principal_outstanding": sum(x["principal_outstanding"] for x in inside)})
    return {
        "from": start, "to": end, "as_at": today,
        "period": {"loans_disbursed": len(disbursed), "disbursed": sum(x["principal"] for x in disbursed),
                   "collected": collected, "interest_income": earned["interest_income"],
                   "fee_income": earned["fee_income"]},
        "position": book.portfolio(loans) | {"par1": late_share(0), "par30": late_share(30), "par90": late_share(90)},
        "ageing": ageing,
        "products": sorted(products.values(), key=lambda x: -x["principal_outstanding"]),
        "monthly": list(monthly.values()),
    }


LOAN_COLUMNS = ["loan_id", "application_id", "product", "disbursed_on", "principal", "total_repayable",
                "paid", "balance", "arrears", "days_overdue", "status"]


def loan_rows(loans: list[dict]) -> list[dict]:
    """For the spreadsheet export: shillings, and no names or phones."""
    def shillings(cents: int) -> str:
        return f"{cents / 100:.2f}"

    return [{
        "loan_id": x["id"], "application_id": x["application_id"], "product": x["terms"]["product_name"],
        "disbursed_on": x["disbursed_on"], "principal": shillings(x["principal"]),
        "total_repayable": shillings(_total(x)), "paid": shillings(x["paid"]), "balance": shillings(x["balance"]),
        "arrears": shillings(x["arrears"]), "days_overdue": x["days_overdue"], "status": x["status"],
    } for x in loans]
