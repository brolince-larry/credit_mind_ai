"""Dashboard figures."""
from datetime import date, datetime, timedelta

from creditmind.lending.dashboard import dashboard

TODAY = date(2026, 3, 31)


def at(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, 12).astimezone()


def assessment(ago: int, probability=0.05, decision=None, factors=None, number=1):
    return {"id": number, "application_id": number, "created_at": at(TODAY - timedelta(days=ago)), "status": "x",
            "probability": probability, "decision": decision, "factors": factors, "full_name": None, "amount": 1.0}


def loan(disbursed: date, due: date, number=1):
    row = {"number": 1, "due": due.isoformat(), "amount": 1100, "interest": 100, "fee": 0, "principal": 1000}
    return {"id": number, "disbursed_on": disbursed, "principal": 1000, "schedule": [row]}


def build(assessments=(), loans=(), payments=(), income=(), days=30):
    return dashboard(list(assessments), list(loans), list(payments), list(income), days, TODAY)


def test_counts_compare_with_the_period_before():
    found = build([assessment(1, decision="approve"), assessment(2), assessment(40)])
    assert found["kpis"]["applications"]["value"] == 2 and found["kpis"]["applications"]["change"] == 1.0
    assert sum(found["kpis"]["applications"]["series"]) == 2
    assert found["kpis"]["approved"]["value"] == 1 and found["kpis"]["approved"]["change"] is None


def test_risk_levels_and_unscored():
    found = build([assessment(1, p) for p in (0.05, 0.10, 0.19, 0.20, None)])
    assert found["risk"] == {"low": 1, "medium": 2, "high": 1}


def test_factors_are_averaged_over_everything_explained():
    factor = {"label": "Debt", "contribution": 0.6}
    found = build([assessment(1, factors=[factor], number=1), assessment(1, factors=[], number=2),
                   assessment(1, factors=None, number=3)])
    assert found["factors"] == [{"label": "Debt", "contribution": 0.3, "share": 0.5}]


def test_loans_at_risk_and_the_monthly_trend():
    late = loan(date(2026, 1, 1), date(2026, 2, 1))
    paid = loan(date(2026, 1, 1), date(2026, 2, 1), number=2)
    payments = [{"loan_id": 2, "amount": 1100, "created_at": at(date(2026, 1, 20))}]
    income = [{"amount": -100, "created_at": at(date(2026, 1, 20))}]
    found = build(loans=[late, paid], payments=payments, income=income)

    assert found["kpis"]["at_risk"]["value"] == 1
    trend = {point["month"]: point for point in found["trend"]}
    assert len(found["trend"]) == 6 and trend["2025-12"]["yield"] is None  # nothing lent yet
    assert trend["2026-01"]["par30"] == 0 and trend["2026-03"]["par30"] == 1
    assert round(trend["2026-01"]["yield"], 3) == round(100 * 365 / 31 / 1000, 3)
