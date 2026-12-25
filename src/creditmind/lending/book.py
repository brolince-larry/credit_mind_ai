"""Where a loan stands, worked out from its schedule and the money received."""
from datetime import date

PARTS = ("interest", "fee", "principal")  # the order a payment is applied within an instalment


def allocate(schedule: list[dict], paid: int) -> dict:
    """How a total amount paid divides up, oldest instalment first."""
    totals = dict.fromkeys(PARTS, 0)
    for row in schedule:
        for part in PARTS:
            used = min(paid, row[part])
            totals[part] += used
            paid -= used
    return totals


def ledger_entries(schedule: list[dict], before: int, after: int) -> list[tuple[str, int]]:
    """Balanced double entry (debit +, credit -) for total receipts moving from `before` to `after`.

    A reversal is simply `after` below `before`.
    """
    old, new = allocate(schedule, before), allocate(schedule, after)
    entries = [("cash", after - before),
               ("loan_principal", old["principal"] - new["principal"]),
               ("interest_income", old["interest"] - new["interest"]),
               ("fee_income", old["fee"] - new["fee"])]
    return [(account, amount) for account, amount in entries if amount]


def disbursement_entries(principal: int) -> list[tuple[str, int]]:
    return [("loan_principal", principal), ("cash", -principal)]


def state(schedule: list[dict], paid: int, today: date) -> dict:
    total = sum(row["amount"] for row in schedule)
    covered, oldest_unpaid, due_so_far, next_due = 0, None, 0, None
    for row in schedule:
        covered += row["amount"]
        day = date.fromisoformat(row["due"])
        if day < today:  # an instalment due today is not late yet
            due_so_far += row["amount"]
        if covered > paid:
            if day < today:
                oldest_unpaid = oldest_unpaid or day
            elif next_due is None:
                next_due = {"due": row["due"], "amount": min(row["amount"], covered - paid)}
    arrears = max(0, due_so_far - paid)
    return {
        "paid": paid, "balance": total - paid, "arrears": arrears,
        "days_overdue": (today - oldest_unpaid).days if arrears else 0, "next_due": next_due,
        "principal_outstanding": sum(row["principal"] for row in schedule) - allocate(schedule, paid)["principal"],
        "status": "closed" if paid >= total else "in_arrears" if arrears else "active",
    }


def portfolio(loans: list[dict]) -> dict:
    """Totals over loan states. PAR30: share of money still out that is on loans over 30 days late."""
    out = sum(loan["principal_outstanding"] for loan in loans)
    late = sum(loan["principal_outstanding"] for loan in loans if loan["days_overdue"] > 30)
    return {"loans": len(loans), "open": sum(loan["status"] != "closed" for loan in loans),
            "in_arrears": sum(loan["status"] == "in_arrears" for loan in loans),
            "principal_outstanding": out, "arrears": sum(loan["arrears"] for loan in loans),
            "received": sum(loan["paid"] for loan in loans), "par30": late / out if out else 0.0}
