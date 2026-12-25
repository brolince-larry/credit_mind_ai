from datetime import date, timedelta
from pathlib import Path

import pytest

from creditmind.lending import book
from creditmind.lending.products import Catalogue, add_months, affordability, quote

CATALOGUE = Catalogue.load(Path(__file__).resolve().parents[2] / "config" / "products.toml")
PHONE, BUSINESS = CATALOGUE.products["phone"], CATALOGUE.products["business"]
START = date(2027, 1, 31)


def test_flat_quote_adds_up_exactly():
    q = quote(PHONE, 2_000_000, 6, "monthly", START)  # a 20,000 phone
    assert q["deposit"] == 300_000 and q["principal"] == 1_700_000
    assert q["interest"] == 255_000 and q["fee"] == 34_000  # 30% a year for half a year; 2%
    assert q["total_repayable"] == sum(r["amount"] for r in q["schedule"]) == 1_989_000
    assert sum(r["principal"] for r in q["schedule"]) == q["principal"]
    assert [r["due"] for r in q["schedule"][:2]] == ["2027-02-28", "2027-03-31"]


@pytest.mark.parametrize("frequency,count", [("weekly", 26), ("monthly", 6)])
def test_reducing_balance_repays_the_principal(frequency, count):
    q = quote(BUSINESS, 10_000_000, 6, frequency, START)
    assert len(q["schedule"]) == count
    assert sum(r["principal"] for r in q["schedule"]) == 10_000_000
    assert q["schedule"][0]["interest"] > q["schedule"][-1]["interest"]
    assert all(r["principal"] > 0 for r in q["schedule"])


@pytest.mark.parametrize("amount,months,frequency", [
    (100, 6, "monthly"), (2_000_000, 48, "monthly"), (2_000_000, 6, "hourly")])
def test_quote_outside_the_product_is_refused(amount, months, frequency):
    with pytest.raises(ValueError):
        quote(PHONE, amount, months, frequency, START)


def test_month_ends():
    assert add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)
    assert add_months(date(2027, 12, 15), 1) == date(2028, 1, 15)


def test_affordability_uses_what_is_left():
    check = affordability(1_200_000, "monthly", 6_000_000, 2_500_000, 1_000_000, 0.5)
    assert (check["disposable"], check["left_after"], check["affordable"]) == (2_500_000, 1_300_000, True)
    assert not affordability(1_300_000, "monthly", 6_000_000, 2_500_000, 1_000_000, 0.5)["affordable"]
    assert affordability(100_000, "weekly", 6_000_000, 0, 0, 0.5)["monthly_instalment"] == 433_333
    assert not affordability(1, "monthly", 100, 500, 0, 0.5)["affordable"]


def test_ledger_entries_balance_and_reversal_undoes_them():
    schedule = quote(PHONE, 2_000_000, 6, "monthly", START)["schedule"]
    paid = book.ledger_entries(schedule, 0, 500_000)
    assert sum(amount for _, amount in paid) == 0 and dict(paid)["cash"] == 500_000
    undone = book.ledger_entries(schedule, 500_000, 0)
    assert dict(undone) == {account: -amount for account, amount in paid}


def test_arrears_and_closing():
    schedule = quote(PHONE, 2_000_000, 6, "monthly", START)["schedule"]
    instalment, total = schedule[0]["amount"], sum(r["amount"] for r in schedule)
    first = date.fromisoformat(schedule[0]["due"])

    on_the_day = book.state(schedule, 0, first)
    assert on_the_day["status"] == "active" and on_the_day["next_due"]["amount"] == instalment
    late = book.state(schedule, 1000, first + timedelta(days=10))
    assert (late["status"], late["arrears"], late["days_overdue"]) == ("in_arrears", instalment - 1000, 10)
    caught_up = book.state(schedule, instalment, first + timedelta(days=10))
    assert caught_up["status"] == "active" and caught_up["days_overdue"] == 0
    closed = book.state(schedule, total, first + timedelta(days=999))
    assert (closed["status"], closed["balance"], closed["principal_outstanding"]) == ("closed", 0, 0)

    very_late = book.state(schedule, 0, first + timedelta(days=31))
    assert book.portfolio([very_late, closed])["par30"] == 1.0
