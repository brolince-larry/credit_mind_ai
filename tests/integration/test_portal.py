"""The customer app through the API and a real database."""
import re
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from creditmind.api.app import create_app
from creditmind.mpesa.gateway import Simulator

from test_lending_flow import (FAY, KEY, KEYS, OFFER, URL, StubService, approved, client, disburse,  # noqa: F401
                               pytestmark, store)

BROWSER = {"X-CreditMind": "1"}


class Sms:
    simulated = True

    def __init__(self):
        self.sent = []

    def send(self, phone, text):
        self.sent.append((phone, re.search(r"\b\d{6}\b", text).group()))


@pytest.fixture
def sms():
    return Sms()


@pytest.fixture
def app(store, sms):
    return create_app(StubService(), KEYS, store, cookie_secure=False, mpesa=Simulator(), sms=sms)


def new_phone() -> str:
    return f"2547{uuid4().int % 10**8:08d}"


def register(staff, assessment, phone, name="Amina Otieno") -> int:
    number = staff.get(f"/v1/assessments/{assessment}").json()["application_id"]
    response = staff.post(f"/v1/customers/{number}/details", json={"full_name": name, "phone": phone})
    assert response.status_code == 201, response.text
    return number


def sign_in(app, sms, phone) -> TestClient:
    mine = TestClient(app, headers=BROWSER)
    assert mine.post("/v1/portal/code", json={"phone": phone}).status_code == 202
    assert mine.post("/v1/portal/session", json={"phone": phone, "code": sms.sent[-1][1]}).status_code == 200
    return mine


def test_offer_pay_and_see_only_your_own(app, sms):
    staff = TestClient(app, headers=KEY)
    phone = new_phone()
    assessment, _ = approved(staff)
    register(staff, assessment, phone)
    offer = staff.post(f"/v1/assessments/{assessment}/offers", json=OFFER).json()["id"]
    mine = sign_in(app, sms, "0" + phone[3:])

    me = mine.get("/v1/portal/me").json()
    assert me["name"] == "Amina Otieno" and me["loans"] == [] and me["offers"][0]["id"] == offer
    assert mine.post(f"/v1/portal/offers/{offer}/accept").status_code == 200
    assert mine.post(f"/v1/portal/offers/{offer}/accept").status_code == 200  # twice does no harm
    waiting = next(x for x in staff.get("/v1/offers").json() if x["id"] == offer)
    assert waiting["accepted_at"] is not None

    loan = staff.post(f"/v1/offers/{offer}/accept", headers=FAY,
                      json={"agreement_reference": "AG", "disbursement_reference": str(uuid4())}).json()["loan_id"]
    asked = mine.post(f"/v1/portal/loans/{loan}/pay", json={"amount": 100_000})
    assert asked.status_code == 201, asked.text
    request = asked.json()["checkout_request_id"]
    assert mine.post(f"/v1/portal/loans/{loan}/pay", json={"amount": 100_000}).status_code == 409
    assert mine.post(f"/v1/portal/mpesa/{request}/simulate", json={"pays": True}).json()["status"] == "paid"
    # an earlier cancelled request is not reported once a later one has been paid
    pay = f"/v1/portal/loans/{loan}/pay"
    cancelled = mine.post(pay, json={"amount": 100}).json()["checkout_request_id"]
    mine.post(f"/v1/portal/mpesa/{cancelled}/simulate", json={"pays": False})
    last = mine.post(pay, json={"amount": 100}).json()["checkout_request_id"]
    mine.post(f"/v1/portal/mpesa/{last}/simulate", json={"pays": True})
    detail = mine.get(f"/v1/portal/loans/{loan}").json()
    assert detail["paid"] == 100_100 and detail["request"] is None and "reason" not in detail["payments"][0]

    # another customer learns nothing about this loan
    other_phone = new_phone()
    register(staff, approved(staff)[0], other_phone, "Brian Kip")
    other = sign_in(app, sms, other_phone)
    assert other.get("/v1/portal/me").json()["loans"] == []
    assert other.get(f"/v1/portal/loans/{loan}").status_code == 404
    assert other.post(f"/v1/portal/loans/{loan}/pay", json={"amount": 100_000}).status_code == 404
    assert other.post(f"/v1/portal/mpesa/{request}/check").status_code == 404
    assert other.post(f"/v1/portal/offers/{offer}/accept").status_code == 404


def test_customer_and_staff_sessions_stay_apart(app, sms):
    staff = TestClient(app, headers=KEY)
    phone = new_phone()
    register(staff, approved(staff)[0], phone)
    mine = sign_in(app, sms, phone)
    for path in ("/v1/loans", "/v1/dashboard", "/v1/session", "/v1/assessments"):
        assert mine.get(path).status_code == 401, path
    assert TestClient(app, headers=KEY).get("/v1/portal/me").status_code == 401
    # a correction by staff ends access at once
    number = mine.get("/v1/portal/me").status_code
    assert number == 200
    register(staff, approved(staff)[0], phone, "Someone Else")  # now two names share the phone
    assert mine.get("/v1/portal/me").status_code == 401


def test_codes_are_private_limited_and_used_once(app, sms):
    staff = TestClient(app, headers=KEY)
    visitor = TestClient(app, headers=BROWSER)
    stranger = visitor.post("/v1/portal/code", json={"phone": new_phone()})
    assert stranger.status_code == 202 and stranger.json() == {"sent": True} and sms.sent == []

    phone = new_phone()
    register(staff, approved(staff)[0], phone)
    visitor.post("/v1/portal/code", json={"phone": phone})
    code = sms.sent[-1][1]
    wrong = f"{(int(code) + 1) % 10**6:06d}"
    for _ in range(5):
        assert visitor.post("/v1/portal/session", json={"phone": phone, "code": wrong}).status_code == 401
    assert visitor.post("/v1/portal/session", json={"phone": phone, "code": code}).status_code == 401  # too many tries
    with psycopg.connect(URL) as connection:  # the code itself is not stored
        stored = connection.execute("SELECT code_hash FROM customer_codes WHERE phone = %s", (phone,)).fetchall()
    assert all(code not in row[0] for row in stored)


def test_code_limit_single_use_and_switched_off(store, app, sms, client):  # noqa: F811
    staff = TestClient(app, headers=KEY)
    phone = new_phone()
    register(staff, approved(staff)[0], phone)
    mine = sign_in(app, sms, phone)
    again = TestClient(app, headers=BROWSER).post("/v1/portal/session", json={"phone": phone, "code": sms.sent[-1][1]})
    assert again.status_code == 401
    assert mine.delete("/v1/portal/session").status_code == 204
    assert mine.get("/v1/portal/me").status_code == 401
    assert store.save_code(phone, "1") and store.save_code(phone, "2") and not store.save_code(phone, "3")
    assert client.post("/v1/portal/code", json={"phone": phone}, headers=BROWSER).status_code == 503
    assert TestClient(app).post("/v1/portal/code", json={"phone": phone}).status_code == 403  # no browser header
