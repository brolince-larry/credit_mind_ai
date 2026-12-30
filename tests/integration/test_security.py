"""Attacks that must fail. Runs through the API with the restricted database login."""
import os
import re
from uuid import uuid4

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from test_lending_flow import FAY, KEY, KEYS, StubService, approved, disburse, store  # noqa: F401

from creditmind.api.app import create_app
from creditmind.auth.passwords import hash_password
from creditmind.auth.service import MAX_FAILURES, AuthService
from creditmind.mpesa.gateway import Simulator

URL = os.environ.get("CREDITMIND_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="CREDITMIND_TEST_DATABASE_URL is not set")
BROWSER = {"X-CreditMind": "1"}
PASSWORD = "a-long-test-password"
# anyone may call these: they are how you sign in or out
PUBLIC = {("POST", "/v1/session"), ("DELETE", "/v1/session"), ("POST", "/v1/portal/code"),
          ("POST", "/v1/portal/session"), ("DELETE", "/v1/portal/session")}
# POSTs that only read
READING = {"/v1/customers/search", "/v1/payments/search", "/v1/quotes", "/v1/reconciliation",
           "/v1/assessments/{assessment_id}/ask"}


class Phone:
    simulated = True

    def __init__(self):
        self.messages = []

    def send(self, number, text):
        self.messages.append(text)


def build(store, sms=None):  # noqa: F811
    return create_app(StubService(), KEYS, store, AuthService(store), cookie_secure=False, sms=sms or Phone(),
                      mpesa=Simulator("t" * 32), id_key="test-id-key")


def routes(app):
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path.startswith("/v1/"):
            path = re.sub(r"\{(application_id|request_id)\}", "1", route.path)
            path = re.sub(r"\{[a-z_]+\}", str(uuid4()), path)
            for method in route.methods:
                yield method, route.path, path


@pytest.fixture
def app(store):  # noqa: F811
    return build(store)


def test_nothing_answers_without_signing_in(app):
    anyone = TestClient(app, headers=BROWSER)
    tried = 0
    for method, template, path in routes(app):
        if (method, template) not in PUBLIC:
            assert anyone.request(method, path).status_code == 401, f"{method} {template}"
            tried += 1
    assert tried > 30  # guards against the loop silently finding no routes


def test_a_forged_key_or_cookie_is_refused(app):
    for headers in ({"X-API-Key": "wrong"}, {"Cookie": "creditmind_session=forged"},
                    {"Cookie": "creditmind_customer=forged"}):
        assert TestClient(app, headers=headers | BROWSER).get("/v1/assessments").status_code == 401


def test_the_administrator_sees_no_lending_data(app):
    admin = TestClient(app, headers={"X-API-Key": KEYS["root@admin"]})
    for method, template, path in routes(app):
        if method == "GET" and not template.startswith(("/v1/session", "/v1/staff", "/v1/portal")):
            assert admin.get(path).status_code == 403, template


def test_the_auditor_cannot_change_anything(app):
    auditor = TestClient(app, headers={"X-API-Key": KEYS["aud@auditor"]})
    for method, template, path in routes(app):
        own_or_public = template.startswith(("/v1/session", "/v1/account", "/v1/portal"))
        # reviewing a warning flag is the one thing an auditor records; it changes no lending record
        if method != "GET" and not own_or_public and template not in READING | {"/v1/fraud/{key}/review"}:
            assert auditor.request(method, path).status_code == 403, template


def account(store, role="officer") -> str:  # noqa: F811
    name = f"sec-{uuid4().hex[:10]}"
    store.add_user(name, hash_password(PASSWORD), role)
    return name


def sign_in(app, name, password=PASSWORD):
    client = TestClient(app, headers=BROWSER)
    return client, client.post("/v1/session", json={"username": name, "password": password})


def test_another_website_cannot_use_a_signed_in_browser(app, store):  # noqa: F811
    client, response = sign_in(app, account(store))
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    del client.headers["X-CreditMind"]  # a forged form cannot add this header
    assert client.post("/v1/consents/withdraw", json={}).status_code == 403


def test_guessing_locks_the_account_and_reveals_nothing(app, store):  # noqa: F811
    name = account(store)
    wrong = sign_in(app, name, "wrong-password-x")[1]
    unknown = sign_in(app, "nobody-here", "wrong-password-x")[1]
    assert (wrong.status_code, wrong.json()) == (unknown.status_code, unknown.json())
    for _ in range(MAX_FAILURES - 1):
        sign_in(app, name, "wrong-password-x")
    assert sign_in(app, name)[1].status_code == 401  # even the right password, while locked


def test_password_attempts_are_rate_limited(app):
    client = TestClient(app, headers=BROWSER)
    answers = [client.post("/v1/session", json={"username": "x", "password": "y"}).status_code for _ in range(11)]
    assert answers[-1] == 429


def test_search_text_is_never_run_as_sql(app, store):  # noqa: F811
    client = TestClient(app, headers=KEY)
    for text in ("' OR '1'='1", "'; DROP TABLE users; --", "%' UNION SELECT password_hash FROM users --"):
        response = client.post("/v1/customers/search", json={"text": text})
        assert response.status_code == 200 and "scrypt" not in response.text
    assert store.list_users() is not None


def test_bad_input_is_not_echoed_back(app):
    response = TestClient(app, headers=KEY).post("/v1/consents/withdraw",
                                                 json={"application_id": "secret-0712345678", "reference": "x"})
    assert response.status_code == 422 and "0712345678" not in response.text


def customer(app, store, phone: str, name: str):  # noqa: F811
    """A borrower with a loan, signed in to the customer app."""
    staff = TestClient(app, headers=KEY)
    assessment, applicant = approved(staff)
    staff.post(f"/v1/customers/{applicant}/details", json={"full_name": name, "phone": phone}).raise_for_status()
    loan = disburse(staff, assessment)
    sms = Phone()
    client = TestClient(build(store, sms), headers=BROWSER)
    client.post("/v1/portal/code", json={"phone": phone}).raise_for_status()
    code = re.search(r"\d{6}", sms.messages[-1])[0]
    client.post("/v1/portal/session", json={"phone": phone, "code": code}).raise_for_status()
    return client, loan


def number() -> str:
    return f"07{uuid4().int % 10**8:08d}"


def test_a_customer_cannot_reach_anothers_loan(app, store):  # noqa: F811
    amina, hers = customer(app, store, number(), "Amina Test")
    brian, his = customer(app, store, number(), "Brian Test")
    assert amina.get(f"/v1/portal/loans/{hers}").status_code == 200
    assert amina.get(f"/v1/portal/loans/{his}").status_code == 404
    assert amina.post(f"/v1/portal/loans/{his}/pay", json={"amount": 100_000}).status_code == 404
    checkout = brian.post(f"/v1/portal/loans/{his}/pay", json={"amount": 100_000}).json()["checkout_request_id"]
    assert amina.post(f"/v1/portal/mpesa/{checkout}/check").status_code == 404
    assert amina.post(f"/v1/portal/mpesa/{checkout}/simulate", json={"pays": True}).status_code == 404
    # and a customer's sign-in opens no staff page
    assert amina.get("/v1/assessments").status_code == 401
    assert amina.get(f"/v1/loans/{his}").status_code == 401


def test_sign_in_codes_cannot_be_guessed(app, store):  # noqa: F811
    staff, phone = TestClient(app, headers=KEY), number()
    _, applicant = approved(staff)
    staff.post(f"/v1/customers/{applicant}/details", json={"full_name": "Code Test", "phone": phone})
    sms = Phone()
    client = TestClient(build(store, sms), headers=BROWSER)
    client.post("/v1/portal/code", json={"phone": phone})
    code = re.search(r"\d{6}", sms.messages[-1])[0]
    for n in range(5):
        wrong = f"{(int(code) + n + 1) % 10**6:06d}"
        assert client.post("/v1/portal/session", json={"phone": phone, "code": wrong}).status_code == 401
    assert client.post("/v1/portal/session", json={"phone": phone, "code": code}).status_code == 401


def test_an_officer_cannot_take_over_a_customers_app(app, store):  # noqa: F811
    phone, stolen = number(), number()
    customer(app, store, phone, "Victim Test")
    officer = TestClient(app, headers=KEY)
    applicant = officer.post("/v1/customers/search", json={"text": phone}).json()[0]["application_id"]

    changed = officer.post(f"/v1/customers/{applicant}/details", json={"full_name": "Victim Test", "phone": stolen})
    assert changed.status_code == 202 and changed.json() == {"recorded": False}
    request = officer.get(f"/v1/customers/{applicant}").json()["phone_change"]
    own = officer.post(f"/v1/phone-changes/{request['id']}/answer", json={"approve": True})
    assert own.status_code == 409  # not by whoever asked

    sms = Phone()  # nothing is sent to the new number while it waits
    TestClient(build(store, sms), headers=BROWSER).post("/v1/portal/code", json={"phone": stolen})
    assert sms.messages == []

    finance = TestClient(app, headers=FAY)
    assert finance.post(f"/v1/phone-changes/{request['id']}/answer", json={"approve": True}).status_code == 200
    TestClient(build(store, sms), headers=BROWSER).post("/v1/portal/code", json={"phone": stolen})
    assert len(sms.messages) == 1
    assert finance.post(f"/v1/phone-changes/{request['id']}/answer", json={"approve": True}).status_code == 404


def test_a_rejected_or_replaced_phone_change_does_nothing(app, store):  # noqa: F811
    officer, finance = TestClient(app, headers=KEY), TestClient(app, headers=FAY)
    _, applicant = approved(officer)
    path, first = f"/v1/customers/{applicant}/details", number()
    assert officer.post(path, json={"full_name": "New Person", "phone": first}).status_code == 201

    def ask() -> int:
        officer.post(path, json={"full_name": "New Person", "phone": number()})
        return officer.get(f"/v1/customers/{applicant}").json()["phone_change"]["id"]

    replaced, latest = ask(), ask()
    waiting = [x["id"] for x in finance.get("/v1/phone-changes").json()]
    assert latest in waiting and replaced not in waiting
    assert finance.post(f"/v1/phone-changes/{replaced}/answer", json={"approve": True}).status_code == 404
    assert finance.post(f"/v1/phone-changes/{latest}/answer", json={"approve": False}).status_code == 200
    page = officer.get(f"/v1/customers/{applicant}").json()
    assert page["details"]["phone"] == "254" + first[1:] and page["phone_change"] is None


def test_a_first_phone_on_an_existing_loan_needs_approval(app, store):  # noqa: F811
    officer = TestClient(app, headers=KEY)
    assessment, applicant = approved(officer)
    disburse(officer, assessment)
    response = officer.post(f"/v1/customers/{applicant}/details",
                            json={"full_name": "Late Details", "phone": number()})
    assert response.status_code == 202
    assert officer.get(f"/v1/customers/{applicant}").json()["details"] is None


def test_the_payment_callback_needs_its_secret(app):
    body = {"Body": {"stkCallback": {"CheckoutRequestID": "x", "ResultCode": 0}}}
    assert TestClient(app).post(f"/mpesa/callback/{'z' * 32}", json=body).status_code == 404


def test_the_money_desk_cannot_approve_and_the_officer_cannot_take_money(app):
    assessment, _ = approved(TestClient(app, headers=KEY))
    finance = TestClient(app, headers=FAY)
    assert finance.post(f"/v1/assessments/{assessment}/decisions",
                        json={"decision": "approve", "reason": "x"}).status_code == 403
    assert TestClient(app, headers=KEY).post(f"/v1/loans/{uuid4()}/payments",
                                             json={"amount": 1, "reference": "abc"}).status_code == 403
