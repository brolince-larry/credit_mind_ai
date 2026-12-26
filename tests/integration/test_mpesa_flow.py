"""M-PESA payments through the API and a real database, with the simulator."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from creditmind.api.app import create_app
from creditmind.mpesa.gateway import Simulator
from test_lending_flow import (AUDITOR, COL, FAY, KEY, KEYS, StubService, approved, disburse,  # noqa: F401
                               pytestmark, store)


@pytest.fixture
def gateway():
    return Simulator("callback-token")


@pytest.fixture
def client(store, gateway):  # noqa: F811
    return TestClient(create_app(StubService(), KEYS, store, mpesa=gateway), headers=KEY)


@pytest.fixture
def loan(client):
    return disburse(client, approved(client)[0])


def ask(client, loan, amount=500_000) -> str:
    response = client.post(f"/v1/loans/{loan}/mpesa", json={"phone": "0712345678", "amount": amount}, headers=FAY)
    assert response.status_code == 201, response.text
    return response.json()["checkout_request_id"]


def confirmation(checkout, amount=5000, receipt=None) -> dict:
    return {"Body": {"stkCallback": {"CheckoutRequestID": checkout, "ResultCode": 0, "CallbackMetadata": {"Item": [
        {"Name": "Amount", "Value": amount}, {"Name": "MpesaReceiptNumber", "Value": receipt or uuid4().hex[:10]}]}}}}


def paid(client, loan) -> int:
    return client.get(f"/v1/loans/{loan}").json()["paid"]


URL_ = "/mpesa/callback/callback-token"


def test_a_confirmed_payment_posts_once(client, gateway, loan):
    checkout = ask(client, loan)
    gateway.outcomes[checkout] = 0
    body = confirmation(checkout)
    stranger = TestClient(client.app)  # Safaricom sends no key
    assert stranger.post(URL_, json=body).json()["ResultCode"] == 0
    assert stranger.post(URL_, json=body).status_code == 200
    assert stranger.post(URL_, json=confirmation(checkout, receipt="ANOTHER")).status_code == 200
    record = client.get(f"/v1/loans/{loan}").json()
    assert record["paid"] == 500_000 and len(record["payments"]) == 1
    assert record["mpesa"][0]["status"] == "paid" and record["mpesa"][0]["phone"] == "2547*****678"


def test_a_confirmation_alone_posts_nothing(client, gateway, loan):
    checkout = ask(client, loan)
    stranger = TestClient(client.app)
    assert stranger.post("/mpesa/callback/wrong", json=confirmation(checkout)).status_code == 404
    assert stranger.post(URL_, json=confirmation("unknown")).status_code == 200
    stranger.post(URL_, json=confirmation(checkout))  # M-PESA cannot confirm it yet
    assert paid(client, loan) == 0
    assert client.get(f"/v1/loans/{loan}").json()["mpesa"][0]["status"] == "unconfirmed"

    gateway.outcomes[checkout] = 0  # later M-PESA can
    check = client.post(f"/v1/mpesa/{checkout}/check", headers=FAY)
    assert check.json() == {"status": "paid"} and paid(client, loan) == 500_000


def test_wrong_amount_needs_a_person(client, gateway, loan):
    checkout = ask(client, loan)
    gateway.outcomes[checkout] = 0
    TestClient(client.app).post(URL_, json=confirmation(checkout, amount=1))
    assert paid(client, loan) == 0
    assert client.get(f"/v1/loans/{loan}").json()["mpesa"][0]["status"] == "needs_attention"


def test_asking_to_pay(client, gateway, loan):
    path = f"/v1/loans/{loan}/mpesa"
    body = {"phone": "0712345678", "amount": 500_000}
    for who in (KEY, COL, AUDITOR):
        assert client.post(path, json=body, headers=who).status_code == 403
    assert client.post(path, json=body | {"amount": 150}, headers=FAY).status_code == 422
    assert client.post(path, json=body | {"amount": 10**9}, headers=FAY).status_code == 409
    assert client.post(path, json=body | {"phone": "123456789"}, headers=FAY).status_code == 400
    checkout = ask(client, loan)
    assert client.post(path, json=body, headers=FAY).status_code == 409  # one prompt at a time
    cancelled = client.post(f"/v1/mpesa/{checkout}/simulate", json={"pays": False}, headers=FAY)
    assert cancelled.json() == {"status": "failed"} and paid(client, loan) == 0

    again = ask(client, loan)
    assert client.post(f"/v1/mpesa/{again}/simulate", json={"pays": True}, headers=FAY).json() == {"status": "paid"}


def test_statement_reconciliation(client, gateway, loan):
    checkout = ask(client, loan)
    gateway.outcomes[checkout] = 0
    receipt = uuid4().hex[:10]
    TestClient(client.app).post(URL_, json=confirmation(checkout, receipt=receipt))
    text = f"Receipt No.,Paid In\n{receipt},5000\nNOTOURS,10\n"
    result = client.post("/v1/reconciliation", json={"statement": text}).json()
    assert result["matched"] == 1 and result["not_in_books"] == [{"reference": "NOTOURS", "amount": 1000}]


def test_mpesa_off(store):  # noqa: F811
    client = TestClient(create_app(StubService(), KEYS, store), headers=KEY)
    assert client.get("/v1/mpesa").json() == {"enabled": False, "simulated": False}
    assert client.post("/mpesa/callback/x", json={}).status_code == 503
