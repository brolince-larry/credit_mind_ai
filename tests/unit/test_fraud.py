"""The warning rules, on hand-made records."""
from datetime import date, datetime, timedelta, timezone

from creditmind.lending.fraud import find_flags

NOW = datetime(2026, 6, 1, tzinfo=timezone.utc)
TODAY = NOW.date()


def person(number, name, phone="1", by="olive"):
    return {"application_id": number, "full_name": name, "phone": phone, "recorded_by": by,
            "registered_by": by, "created_at": NOW}


def attempt(number, other, by="olive"):
    return {"application_id": number, "other_application_id": other, "checked_by": by, "created_at": NOW}


def check(number, digest, by="olive", name="A"):
    return {"application_id": number, "number_hash": digest, "checked_by": by, "full_name": name, "created_at": NOW}


def loan(paid=0, due=TODAY - timedelta(days=45), number=1):
    return {"id": f"loan-{number}", "application_id": number, "assessment_id": "a", "paid": paid,
            "schedule": [{"due": str(due)}], "disbursed_by": "fay", "created_at": NOW}


def flags(**records):
    empty = dict(details=[], identity=[], refused=[], loans=[], approvers={}, reversals=[], mpesa_problems=[])
    return find_flags(**(empty | records), today=TODAY)


def rules(**records):
    return [flag["rule"] for flag in flags(**records)]


def test_nothing_to_report():
    assert rules(details=[person(1, "Ann", "1"), person(2, "Ben", "2")], identity=[check(1, "x")]) == []


def test_a_refused_id_number_is_flagged_once_per_pair():
    [flag] = flags(refused=[attempt(2, 1), attempt(2, 1, by="omar")])
    assert flag["rule"] == "shared_id" and flag["severity"] == "high"
    assert flag["customers"] == [1, 2] and flag["staff"] == ["olive", "omar"] and "2 time" in flag["explanation"]


def test_a_shared_phone_matters_only_under_different_names():
    assert rules(details=[person(1, "Ann  Otieno"), person(2, "ann otieno")]) == []
    assert rules(details=[person(1, "Ann"), person(2, "Ben")]) == ["shared_phone"]


def test_a_new_customer_in_a_group_reopens_the_flag():
    two = flags(details=[person(1, "Ann"), person(2, "Ben")])[0]["key"]
    assert flags(details=[person(2, "Ben"), person(1, "Ann")])[0]["key"] == two
    assert flags(details=[person(1, "Ann"), person(2, "Ben"), person(3, "Cal")])[0]["key"] != two


def test_one_person_on_the_whole_file():
    same = dict(details=[person(1, "Ann")], identity=[check(1, "x")], loans=[loan(paid=5)])
    assert rules(**same, approvers={"a": "olive"}) == ["one_person"]
    assert rules(**same, approvers={"a": "omar"}) == []


def test_nothing_ever_paid():
    assert rules(loans=[loan()]) == ["never_paid"]
    assert rules(loans=[loan(paid=1)]) == []
    assert rules(loans=[loan(due=TODAY - timedelta(days=29))]) == []


def test_only_a_quick_reversal_is_flagged():
    row = {"payment_id": "p", "application_id": 1, "reference": "R", "reason": "typo", "recorded_by": "fay",
           "reversed_by": "fred", "recorded_at": NOW, "reversed_at": NOW + timedelta(hours=2)}
    assert rules(reversals=[row]) == ["quick_reversal"]
    assert rules(reversals=[row | {"reversed_at": NOW + timedelta(days=3)}]) == []


def test_the_most_serious_come_first():
    found = flags(details=[person(1, "Ann"), person(2, "Ben")], refused=[attempt(4, 3)])
    assert [f["severity"] for f in found] == ["high", "medium"]
