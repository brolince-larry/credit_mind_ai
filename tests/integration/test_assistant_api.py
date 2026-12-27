"""Asking about a decision: what is kept, who hears what, and the limits."""
import psycopg
from fastapi.testclient import TestClient

from creditmind.api.app import create_app
from creditmind.assistant.providers import Preview

from test_identity import customer
from test_portal import BROWSER, Sms, new_phone, register, sign_in
from test_lending_flow import (ADMIN, AUDITOR, KEY, KEYS, URL, StubService, approved,  # noqa: F401
                               pytestmark, store)

ASK = {"question": "Why was this referred?"}


def build(store, **kwargs) -> TestClient:  # noqa: F811
    return TestClient(create_app(StubService(), KEYS, store, **{"assistant": Preview()} | kwargs), headers=KEY)


def saved(application: int) -> list:
    with psycopg.connect(URL) as connection:
        return connection.execute(
            """SELECT q.asked_by, a.model FROM assistant_questions q LEFT JOIN assistant_answers a
               ON a.question_id = q.id WHERE q.application_id = %s""", (application,)).fetchall()


def asked_today() -> int:
    with psycopg.connect(URL) as connection:
        return connection.execute(
            "SELECT count(*) FROM assistant_questions WHERE created_at > now() - interval '1 day'").fetchone()[0]


def test_staff_can_ask_and_it_is_recorded(store):  # noqa: F811
    client = build(store)
    assessment, application = customer(client)
    assert client.get("/v1/assistant").json() == {"mode": "preview"}
    result = client.post(f"/v1/assessments/{assessment}/ask", json=ASK, headers=AUDITOR).json()
    assert result["mode"] == "preview"
    assert "Amina" not in result["answer"] and str(application) not in result["answer"]
    assert saved(application) == [("aud", "preview")]
    assert client.post(f"/v1/assessments/{assessment}/ask", json=ASK, headers=ADMIN).status_code == 403
    assert client.post(f"/v1/assessments/{assessment}/ask", json={"question": "x" * 501}).status_code == 422


def test_off_by_default_and_a_daily_limit(store):  # noqa: F811
    off = build(store, assistant=None)
    assessment, _ = customer(off)
    assert off.get("/v1/assistant").json() == {"mode": "off"}
    assert off.post(f"/v1/assessments/{assessment}/ask", json=ASK).status_code == 503

    client = build(store, assistant_daily=asked_today() + 1)
    path = f"/v1/assessments/{assessment}/ask"
    assert client.post(path, json=ASK).status_code == 200
    assert client.post(path, json=ASK).status_code == 429


def test_withdrawn_consent_and_erasure(store):  # noqa: F811
    client = build(store)
    assessment, application = customer(client)
    path = f"/v1/assessments/{assessment}/ask"
    client.post(path, json=ASK)
    reference = client.get(f"/v1/assessments/{assessment}").json()["consent_reference"]
    client.post("/v1/consents/withdraw", json={"application_id": application, "reference": reference})
    assert client.post(path, json=ASK).status_code == 409
    store.erase_application(application, "request")
    assert saved(application) == []


def test_customer_hears_the_letter_only_once_issued(store):  # noqa: F811
    sms = Sms()
    app = create_app(StubService(), KEYS, store, cookie_secure=False, sms=sms, assistant=Preview())
    staff = TestClient(app, headers=KEY)
    phone = new_phone()
    assessment, _ = approved(staff)
    register(staff, assessment, phone)
    mine = sign_in(app, sms, "0" + phone[3:])
    assert mine.get("/v1/portal/me").json()["assistant"] == "preview"

    before = mine.post("/v1/portal/ask", json=ASK).json()["answer"]
    assert "No decision letter" in before
    staff.post(f"/v1/assessments/{assessment}/notice", json={"explanation": "Your application met our checks."})
    assert "was approved" in mine.post("/v1/portal/ask", json=ASK).json()["answer"]

    for _ in range(8):
        assert mine.post("/v1/portal/ask", json=ASK).status_code == 200
    assert mine.post("/v1/portal/ask", json=ASK).status_code == 429  # ten a day each
    assert TestClient(app, headers=BROWSER).post("/v1/portal/ask", json=ASK).status_code == 401
