"""Turn the record of who did what into figures per person. No database here, so it is testable."""
from datetime import date

COUNTED = ("registered_customer", "assessed", "made_offer", "checked_id", "opened_loan",
           "recorded_payment", "reversed_payment", "added_note")
DECISIONS = ("approve", "decline", "refer")
MONTHS = 6


def recent_months(today: date, count: int = MONTHS) -> list[str]:
    """['2026-07', ..., '2026-12'], oldest first."""
    number = today.year * 12 + today.month - 1
    return [f"{n // 12}-{n % 12 + 1:02d}" for n in range(number - count + 1, number + 1)]


def summarise(name: str, actions: list[dict], loans: list[dict], approvers: dict) -> dict:
    """One person's figures. `actions` are theirs; `loans` are all loans with their state."""
    counts = dict.fromkeys(COUNTED, 0)
    decisions = dict.fromkeys(DECISIONS, 0)
    for row in actions:
        if row["action"] == "decided":
            decisions[row["detail"]] += 1
        elif row["action"] in counts:
            counts[row["action"]] += 1

    # how the loans this person approved have gone since; all of them, whatever the period
    theirs = [loan for loan in loans if approvers.get(loan["assessment_id"]) == name]
    overdue = sum(loan["status"] == "in_arrears" for loan in theirs)
    repaid = sum(loan["status"] == "closed" for loan in theirs)
    return {"counts": counts, "decisions": decisions, "total_actions": len(actions),
            "loans": {"total": len(theirs), "on_track": len(theirs) - overdue - repaid,
                      "repaid": repaid, "overdue": overdue}}


def by_month(actions: list[dict], today: date) -> list[dict]:
    months = dict.fromkeys(recent_months(today), 0)
    for row in actions:
        month = f"{row['at']:%Y-%m}"
        if month in months:
            months[month] += 1
    return [{"month": month, "actions": total} for month, total in months.items()]
