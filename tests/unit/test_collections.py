"""The collections queue."""
from datetime import date, datetime

from creditmind.lending import collections

TODAY = date(2026, 3, 20)


def at(month: int, day: int) -> datetime:
    return datetime(2026, month, day, 12).astimezone()


def note(kind="contact", day=12, promised_on=None, amount=None, month=3):
    return {"kind": kind, "note": "n", "recorded_by": "col", "created_at": at(month, day),
            "promised_on": promised_on, "promised_amount": amount}


def payment(amount, day, reverses=None, reversed=False):
    return {"amount": amount, "created_at": at(3, day), "reverses": reverses, "reversed": reversed}


def loan(days=19, notes=(), payments=(), arrears=1000, number=1):
    return {"id": number, "application_id": number, "full_name": None, "phone": None,
            "terms": {"product_name": "Phone"}, "days_overdue": days, "arrears": arrears, "balance": 5000,
            "notes": list(notes), "payments": list(payments)}


def state(**kwargs) -> str:
    return collections.queue([loan(**kwargs)], TODAY)["items"][0]["state"]


def test_contact_counts_only_since_the_loan_fell_overdue():
    assert state() == "not_contacted"
    assert state(notes=[note()]) == "follow_up"
    assert state(notes=[note(month=1)]) == "not_contacted"
    assert state(notes=[note("dispute")]) == "not_contacted"


def test_a_promise_is_pending_then_kept_or_broken():
    promise = note("promise", promised_on=date(2026, 3, 18), amount=500)
    assert state(notes=[note("promise", promised_on=date(2026, 3, 20), amount=500)]) == "promised"  # due today
    assert state(notes=[promise]) == "broken_promise"
    assert state(notes=[promise], payments=[payment(500, 17)]) == "follow_up"
    assert state(notes=[promise], payments=[payment(499, 17)]) == "broken_promise"
    assert state(notes=[promise], payments=[payment(500, 19)]) == "broken_promise"  # too late
    assert state(notes=[promise], payments=[payment(500, 11)]) == "broken_promise"  # before the promise
    assert state(notes=[promise], payments=[payment(500, 17, reversed=True)]) == "broken_promise"


def test_a_promise_without_an_amount_is_kept_by_any_payment():
    promise = note("promise", promised_on=date(2026, 3, 18))
    assert state(notes=[promise], payments=[payment(1, 15)]) == "follow_up"
    assert state(notes=[promise]) == "broken_promise"


def test_order_counts_and_disputes():
    loans = [
        loan(number=1, notes=[note("promise", promised_on=date(2026, 3, 25), amount=1)], days=90),
        loan(number=2, days=5), loan(number=3, days=40), loan(number=4, notes=[note(), note("dispute")]),
        loan(number=5, notes=[note("promise", promised_on=date(2026, 3, 15), amount=1)], days=19),
    ]
    found = collections.queue(loans, TODAY)
    assert [x["loan_id"] for x in found["items"]] == [5, 3, 2, 4, 1]
    assert found["counts"] == {"broken_promise": 1, "not_contacted": 2, "follow_up": 1, "promised": 1}
    assert found["arrears"] == 5000
    assert [x["disputed"] for x in found["items"]] == [False, False, False, True, False]
