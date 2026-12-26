"""Receipts, statements and portfolio reports, through the API and a real database."""
from datetime import date
from uuid import uuid4

from test_lending_flow import (ADMIN, AUDITOR, FAY, FRED, URL, approved, client, disburse,  # noqa: F401
                               pytestmark, store)


def pay(client, loan, amount) -> str:  # noqa: F811
    response = client.post(f"/v1/loans/{loan}/payments", json={"amount": amount, "reference": str(uuid4())},
                           headers=FAY)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_receipt_and_statement(client):  # noqa: F811
    assessment, _ = approved(client)
    number = client.get(f"/v1/assessments/{assessment}").json()["application_id"]
    client.post(f"/v1/customers/{number}/details", json={"full_name": "Amina Otieno", "phone": "0712345678"})
    loan = disburse(client, assessment)
    first, second = pay(client, loan, 300_000), pay(client, loan, 200_000)

    receipt = client.get(f"/v1/payments/{second}/receipt", headers=AUDITOR).json()
    total = client.get(f"/v1/loans/{loan}/statement").json()["total_repayable"]
    assert receipt["customer_name"] == "Amina Otieno" and receipt["amount"] == 200_000
    assert receipt["balance_after"] == total - 500_000 and receipt["example"] is True

    client.post(f"/v1/payments/{first}/reversals", json={"reason": "wrong loan"}, headers=FRED)
    assert client.get(f"/v1/payments/{first}/receipt").json()["reversed"] is True
    statement = client.get(f"/v1/loans/{loan}/statement", headers=AUDITOR).json()
    assert statement["paid"] == 200_000 and statement["balance"] == total - 200_000
    assert [p["balance"] for p in statement["payments"]] == [total - 300_000, total - 500_000, total - 200_000]
    assert sum(row["paid"] for row in statement["instalments"]) == 200_000


def test_portfolio_report_and_export(client):  # noqa: F811
    before = client.get("/v1/reports/portfolio").json()
    loan = disburse(client, approved(client)[0])
    pay(client, loan, 400_000)
    after = client.get("/v1/reports/portfolio", headers=AUDITOR).json()
    assert after["period"]["loans_disbursed"] == before["period"]["loans_disbursed"] + 1
    assert after["period"]["disbursed"] == before["period"]["disbursed"] + 1_700_000
    assert after["period"]["collected"] == before["period"]["collected"] + 400_000
    assert after["period"]["interest_income"] > before["period"]["interest_income"]
    assert len(after["monthly"]) == 6 and after["to"] == date.today().isoformat()

    export = client.get("/v1/reports/loans.csv", headers=AUDITOR)
    assert export.headers["content-type"].startswith("text/csv") and loan in export.text
    assert "4000.00" in export.text


def test_who_may_read_them_and_what_is_missing(client):  # noqa: F811
    loan = disburse(client, approved(client)[0])
    payment = pay(client, loan, 100_000)
    for path in (f"/v1/payments/{payment}/receipt", f"/v1/loans/{loan}/statement",
                 "/v1/reports/portfolio", "/v1/reports/loans.csv"):
        assert client.get(path, headers=ADMIN).status_code == 403, path
    assert client.get(f"/v1/payments/{uuid4()}/receipt").status_code == 404
    assert client.get(f"/v1/loans/{uuid4()}/statement").status_code == 404
    assert client.get("/v1/reports/portfolio?from=2026-02-01&to=2026-01-01").status_code == 400
    assert client.get("/v1/reports/portfolio?from=nonsense").status_code == 422
