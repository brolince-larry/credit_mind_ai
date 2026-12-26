"""The dashboard's figures, all worked out from the records."""
from datetime import date, timedelta

from creditmind.lending import book
from creditmind.lending.reports import day_of

POINTS = 10  # points in each small trend line
TREND_MONTHS = 6
MEDIUM_RISK, HIGH_RISK = 0.10, 0.20  # probability of default; 20% is where policy asks for review


def _change(now: float, before: float) -> float | None:
    return (now - before) / before if before else None


def standing(loans: list[dict], payments: list[dict], on: date) -> list[dict]:
    """Every loan that existed on a day, as it stood at the end of that day."""
    paid: dict = {}
    for payment in payments:
        if day_of(payment["created_at"]) <= on:
            paid[payment["loan_id"]] = paid.get(payment["loan_id"], 0) + payment["amount"]
    # a day later, so an instalment due that day is not yet late, as everywhere else
    return [book.state(loan["schedule"], paid.get(loan["id"], 0), on) for loan in loans if loan["disbursed_on"] <= on]


def _kpi(events: list[tuple[date, int]], days: int, today: date) -> dict:
    """Sum of (day, amount) over the last `days`, against the same span before, with a trend."""
    start = today - timedelta(days=days)
    edges = [start + timedelta(days=round(days * i / POINTS)) for i in range(POINTS + 1)]

    def between(low: date, high: date) -> int:
        return sum(amount for day, amount in events if low < day <= high)

    value = between(start, today)
    return {"value": value, "change": _change(value, between(start - timedelta(days=days), start)),
            "series": [between(low, high) for low, high in zip(edges, edges[1:])]}


def _trend(loans: list[dict], payments: list[dict], income: list[dict], today: date) -> list[dict]:
    """Month by month: income as a yearly rate on principal out, and the share of it over 30 days late."""
    months = []
    first = today.replace(day=1)
    for _ in range(TREND_MONTHS):
        months.append(first)
        first = (first - timedelta(days=1)).replace(day=1)
    points = []
    for first in reversed(months):
        end = min(today, (first + timedelta(days=31)).replace(day=1) - timedelta(days=1))
        states = standing(loans, payments, end)
        out = sum(x["principal_outstanding"] for x in states)
        late = sum(x["principal_outstanding"] for x in states if x["days_overdue"] > 30)
        earned = -sum(x["amount"] for x in income if first <= day_of(x["created_at"]) <= end)
        days = (end - first).days + 1
        points.append({"month": f"{first:%Y-%m}",
                       "yield": earned * 365 / days / out if out else None,
                       "par30": late / out if out else None})
    return points


def _factors(assessments: list[dict]) -> list[dict]:
    """What most often pushed risk up, by average contribution over all assessments that were explained."""
    explained = [a for a in assessments if a["factors"] is not None]
    totals: dict = {}
    for assessment in explained:
        for factor in assessment["factors"]:
            found = totals.setdefault(factor["label"], [0.0, 0])
            found[0] += factor["contribution"]
            found[1] += 1
    ranked = sorted(totals.items(), key=lambda item: -item[1][0])[:5]
    return [{"label": label, "contribution": total / len(explained), "share": count / len(explained)}
            for label, (total, count) in ranked]


def dashboard(assessments: list[dict], loans: list[dict], payments: list[dict], income: list[dict], days: int,
              today: date) -> dict:
    """`assessments`: the latest of each application over the last 2 x `days`, newest first."""
    start = today - timedelta(days=days)
    current = [a for a in assessments if day_of(a["created_at"]) > start]

    def arrears_on(on: date) -> int:
        return sum(x["status"] == "in_arrears" for x in standing(loans, payments, on))

    series = [arrears_on(start + timedelta(days=round(days * i / POINTS))) for i in range(1, POINTS + 1)]
    scored = [a["probability"] for a in current if a["probability"] is not None]
    return {
        "days": days,
        "kpis": {
            "applications": _kpi([(day_of(a["created_at"]), 1) for a in assessments], days, today),
            "approved": _kpi([(day_of(a["created_at"]), 1) for a in assessments if a["decision"] == "approve"],
                             days, today),
            "disbursed": _kpi([(x["disbursed_on"], x["principal"]) for x in loans], days, today),
            "at_risk": {"value": series[-1], "change": _change(series[-1], arrears_on(start)), "series": series},
        },
        "trend": _trend(loans, payments, income, today),
        "risk": {"low": sum(p < MEDIUM_RISK for p in scored),
                 "medium": sum(MEDIUM_RISK <= p < HIGH_RISK for p in scored),
                 "high": sum(p >= HIGH_RISK for p in scored)},
        "factors": _factors(current),
        "recent": [{k: a[k] for k in ("id", "application_id", "created_at", "full_name", "amount", "probability",
                                      "status", "decision")} for a in current[:5]],
    }
