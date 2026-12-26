"""Who to call today: overdue loans, ordered by what needs doing."""
from datetime import date, timedelta

from creditmind.lending.reports import day_of

# the order they are worked in
STATES = ("broken_promise", "not_contacted", "follow_up", "promised")


def promise_status(note: dict, payments: list[dict], today: date) -> str:
    """Kept when enough money arrived after the promise and by its date. Reversed payments do not count."""
    paid = sum(p["amount"] for p in payments
               if not p["reverses"] and not p["reversed"] and p["created_at"] > note["created_at"]
               and day_of(p["created_at"]) <= note["promised_on"])
    if paid >= (note["promised_amount"] or 1):  # early promises have no amount: any payment keeps them
        return "kept"
    return "pending" if today <= note["promised_on"] else "broken"


def _item(loan: dict, today: date) -> dict:
    since = today - timedelta(days=loan["days_overdue"])  # when the oldest unpaid instalment fell due
    notes = loan["notes"]  # oldest first
    recent = [n for n in notes if day_of(n["created_at"]) >= since]
    promises = [n for n in notes if n["kind"] == "promise" and n["promised_on"] >= since]
    promise = None
    if promises:
        last = promises[-1]
        promise = {"promised_on": last["promised_on"], "amount": last["promised_amount"],
                   "status": promise_status(last, loan["payments"], today)}
    if promise and promise["status"] == "broken":
        state = "broken_promise"
    elif promise and promise["status"] == "pending":
        state = "promised"
    else:
        state = "follow_up" if any(n["kind"] != "dispute" for n in recent) else "not_contacted"
    return {
        "loan_id": loan["id"], "application_id": loan["application_id"], "full_name": loan["full_name"],
        "phone": loan["phone"], "product_name": loan["terms"]["product_name"],
        "days_overdue": loan["days_overdue"], "arrears": loan["arrears"], "balance": loan["balance"],
        "state": state, "disputed": any(n["kind"] == "dispute" for n in recent), "promise": promise,
        "last_note": {k: notes[-1][k] for k in ("kind", "note", "recorded_by", "created_at")} if notes else None,
    }


def queue(loans: list[dict], today: date) -> dict:
    """`loans` are those in arrears, with their state, payments, notes and customer."""
    items = sorted((_item(loan, today) for loan in loans),
                   key=lambda x: (STATES.index(x["state"]), -x["days_overdue"], -x["arrears"]))
    return {"items": items, "arrears": sum(x["arrears"] for x in items),
            "counts": {state: sum(x["state"] == state for x in items) for state in STATES}}
