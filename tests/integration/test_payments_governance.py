"""The payments and governance pages through the API and a real database."""
from uuid import uuid4

from test_lending_flow import (ADMIN, AUDITOR, FAY, FRED, approved, client, disburse,  # noqa: F401
                               pytestmark, store)


def search(client, **body):  # noqa: F811
    response = client.post("/v1/payments/search", json=body, headers=AUDITOR)
    assert response.status_code == 200, response.text
    return response.json()


def test_payments_are_listed_with_totals(client):  # noqa: F811
    loan = disburse(client, approved(client)[0])
    reference = f"PAY_{uuid4().hex}"
    paid = client.post(f"/v1/loans/{loan}/payments", json={"amount": 100_000, "reference": reference}, headers=FAY)
    found = search(client, text=reference.lower())
    assert found["totals"] == {"count": 1, "received": 100_000, "reversed": 0}
    assert found["payments"][0]["method"] == "staff" and found["payments"][0]["loan_id"] == loan
    assert search(client, text=reference, method="mpesa")["payments"] == []
    assert search(client, text="%")["payments"] == []

    client.post(f"/v1/payments/{paid.json()['id']}/reversals", json={"reason": "wrong loan"}, headers=FRED)
    number = found["payments"][0]["application_id"]
    after = search(client, text=str(number))
    assert after["totals"] == {"count": 2, "received": 100_000, "reversed": 100_000}
    assert client.post("/v1/payments/search", json={}, headers=ADMIN).status_code == 403


def test_governance_reports_decisions_by_age(client):  # noqa: F811
    approved(client)
    found = client.get("/v1/governance", headers=AUDITOR).json()
    assert found["audit"] is None and found["gaps"] == []  # no report built for the stub model
    assert [row["band"] for row in found["by_age"]][0] == "Under 25"
    assert client.get("/v1/governance", headers=ADMIN).status_code == 403
    assert client.get("/v1/dashboard").json()["fairness_gaps"] is None
