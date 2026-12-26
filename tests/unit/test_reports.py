"""Statement, receipt and portfolio calculations."""
from datetime import date, datetime
from uuid import uuid4

import pytest

from creditmind.lending import book, reports

SCHEDULE = [
    {"number": 1, "due": "2026-02-01", "amount": 1000, "interest": 100, "fee": 0, "principal": 900},
    {"number": 2, "due": "2026-03-01", "amount": 1000, "interest": 100, "fee": 0, "principal": 900},
]


def at(month: int, day: int) -> datetime:
    return datetime(2026, month, day, 12).astimezone()


def payment(amount, month=1, reverses=None, reversed=False, **extra):
    return {"id": uuid4(), "amount": amount, "created_at": at(month, 15), "reference": f"R{uuid4().hex[:6]}",
            "reverses": reverses, "reversed": reversed, "reason": "wrong" if reverses else None,
            "recorded_by": "fay", "mpesa_checkout_id": None} | extra


def loan(payments, today=date(2026, 3, 15), product="Phone", disbursed=date(2026, 1, 1)):
    paid = sum(p["amount"] for p in payments)
    return {"id": uuid4(), "application_id": 7, "terms": {"product_name": product}, "principal": 1800,
            "agreement_reference": "AG", "disbursed_on": disbursed, "schedule": SCHEDULE,
            "payments": payments} | book.state(SCHEDULE, paid, today)


def test_statement_runs_the_balance_and_fills_oldest_instalments_first():
    first = payment(600, reversed=True)
    found = reports.statement(loan([first, payment(-600, reverses=first["id"]), payment(1300, month=2)]))
    assert [line["balance"] for line in found["payments"]] == [1400, 2000, 700]
    assert [row["paid"] for row in found["instalments"]] == [1000, 300]
    assert (found["total_repayable"], found["interest"], found["paid"], found["balance"]) == (2000, 200, 1300, 700)


def test_receipt_gives_the_balance_after_that_payment():
    first, second = payment(600), payment(500, month=2, mpesa_checkout_id="ws_1")
    record = loan([first, second])
    assert reports.receipt(record, first["id"])["balance_after"] == 1400
    later = reports.receipt(record, second["id"])
    assert later["balance_after"] == 900 and later["method"] == "M-PESA"


def test_no_receipt_for_a_reversal_and_a_reversed_one_says_so():
    first = payment(600, reversed=True)
    back = payment(-600, reverses=first["id"])
    record = loan([first, back])
    assert reports.receipt(record, first["id"])["reversed"]
    assert reports.receipt(record, back["id"]) is None and reports.receipt(record, uuid4()) is None


def test_portfolio_report():
    late = loan([], today=date(2026, 3, 15))  # 42 days late
    paid_up = loan([payment(2000)], product="Solar")
    payments = [payment(2000), payment(500, month=2), payment(-500, month=3), payment(100, month=6)]
    income = [{"account": "interest_income", "amount": -200, "created_at": at(1, 15)},
              {"account": "fee_income", "amount": -50, "created_at": at(6, 1)}]
    found = reports.portfolio_report([late, paid_up], payments, income, date(2026, 1, 1), date(2026, 3, 31),
                                     date(2026, 3, 15))

    assert found["period"] == {"loans_disbursed": 2, "disbursed": 3600, "collected": 2000,
                               "interest_income": 200, "fee_income": 0}
    assert [m["collected"] for m in found["monthly"]] == [2000, 500, -500]
    assert [m["disbursed"] for m in found["monthly"]] == [3600, 0, 0]
    assert (found["position"]["par1"], found["position"]["par30"], found["position"]["par90"]) == (1.0, 1.0, 0.0)
    assert [a["loans"] for a in found["ageing"]] == [0, 0, 1, 0, 0]
    assert [(p["product_name"], p["loans"]) for p in found["products"]] == [("Phone", 1), ("Solar", 0)]


def test_periods():
    assert reports.default_period(date(2026, 3, 15)) == (date(2025, 10, 1), date(2026, 3, 15))
    with pytest.raises(ValueError, match="after"):
        reports.check_period(date(2026, 2, 1), date(2026, 1, 1))
    reports.check_period(date(2024, 2, 1), date(2026, 1, 31))
    with pytest.raises(ValueError, match="at most"):
        reports.check_period(date(2024, 1, 1), date(2026, 1, 1))


def test_export_is_in_shillings():
    row = reports.loan_rows([loan([payment(150)])])[0]
    assert (row["principal"], row["paid"], row["balance"]) == ("18.00", "1.50", "18.50")
    assert set(row) == set(reports.LOAN_COLUMNS)
