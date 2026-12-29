"""The whole lending journey through the API and a real database."""
import os
from datetime import date
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from creditmind.api.app import create_app
from creditmind.storage.postgres import APP_ROLE, PostgresStore, Refused

URL = os.environ.get("CREDITMIND_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="CREDITMIND_TEST_DATABASE_URL is not set")
KEYS = {"alice": "k", "fay@finance": "f", "fred@finance": "f2", "col@collections": "c", "root@admin": "a",
        "aud@auditor": "r"}


def key(value: str) -> dict:
    return {"X-API-Key": value}


KEY, FAY, FRED, COL, ADMIN, AUDITOR = map(key, ["k", "f", "f2", "c", "a", "r"])


class StubScoring:
    def input_fields(self):
        return {"SK_ID_CURR": float, "AMT_CREDIT": float}


class StubService:
    scoring = StubScoring()

    def assess(self, application):
        return {"model_version": "m@1", "policy_version": "p", "policy_sha256": "x", "status": "needs_review"}


@pytest.fixture(scope="module")
def store():
    store = PostgresStore(URL)
    store.create_tables()
    return store


@pytest.fixture
def client(store):
    return TestClient(create_app(StubService(), KEYS, store), headers=KEY)


def approved(client) -> tuple[str, int]:
    applicant = uuid4().int % 10**12
    response = client.post("/v1/assessments", json={"SK_ID_CURR": applicant, "AMT_CREDIT": 100_000,
                                                    "consent_reference": "CF"})
    assessment = response.json()["assessment_id"]
    client.post(f"/v1/assessments/{assessment}/decisions", json={"decision": "approve", "reason": "ok"})
    return assessment, int(response.json().get("application_id") or applicant)


OFFER = {"product_id": "phone", "amount": 2_000_000, "months": 6, "frequency": "monthly",
         "monthly_income": 6_000_000, "monthly_expenses": 2_500_000, "monthly_obligations": 0}


def disburse(client, assessment) -> str:
    offer = client.post(f"/v1/assessments/{assessment}/offers", json=OFFER)
    assert offer.status_code == 201, offer.text
    accepted = client.post(f"/v1/offers/{offer.json()['id']}/accept",
                           json={"agreement_reference": "AG-1", "disbursement_reference": str(uuid4())}, headers=FAY)
    assert accepted.status_code == 201, accepted.text
    return accepted.json()["loan_id"]


def test_offer_disburse_pay_and_reverse(client, store):
    assessment, applicant = approved(client)
    before = store.trial_balance()
    loan = disburse(client, assessment)
    reference = str(uuid4())
    body = {"amount": 500_000, "reference": reference}

    paid = client.post(f"/v1/loans/{loan}/payments", json=body, headers=FAY).json()
    again = client.post(f"/v1/loans/{loan}/payments", json=body, headers=FAY).json()
    assert not paid["duplicate"] and again["duplicate"] and again["id"] == paid["id"]
    assert client.get(f"/v1/loans/{loan}").json()["paid"] == 500_000
    assert client.post(f"/v1/loans/{loan}/payments", json=body | {"amount": 1}, headers=FAY).status_code == 409
    too_much = {"amount": 99_000_000, "reference": str(uuid4())}
    assert client.post(f"/v1/loans/{loan}/payments", json=too_much, headers=FAY).status_code == 409

    reverse = f"/v1/payments/{paid['id']}/reversals"
    own = client.post(reverse, json={"reason": "wrong loan"}, headers=FAY)
    assert own.status_code == 409  # whoever recorded it cannot also reverse it
    assert client.post(reverse, json={"reason": "wrong loan"}, headers=FRED).status_code == 201
    assert client.post(reverse, json={"reason": "wrong loan"}, headers=FRED).status_code == 409
    record = client.get(f"/v1/loans/{loan}").json()
    assert record["paid"] == 0 and len(record["payments"]) == 2  # nothing was deleted

    after = store.trial_balance()
    change = {k: after.get(k, 0) - before.get(k, 0) for k in after}
    assert sum(change.values()) == 0
    assert change["loan_principal"] == 1_700_000 and change["cash"] == -1_700_000

    with pytest.raises(Refused):  # a borrower's records are kept
        store.erase_application(applicant, "request")


def test_lending_rules(client):
    assessment, _ = approved(client)
    offers = f"/v1/assessments/{assessment}/offers"
    assert client.post(offers, json=OFFER | {"monthly_income": 2_600_000}).status_code == 409  # unaffordable
    assert client.post(offers, json=OFFER | {"amount": 99}).status_code == 400
    # more than was assessed (100,000)
    big = OFFER | {"product_id": "business", "amount": 20_000_000, "monthly_income": 90_000_000}
    assert client.post(offers, json=big).status_code == 409
    client.post(f"/v1/assessments/{assessment}/decisions", json={"decision": "decline", "reason": "changed"})
    assert client.post(offers, json=OFFER).status_code == 409

    second, _ = approved(client)
    disburse(client, second)
    assert client.post(f"/v1/assessments/{second}/offers", json=OFFER).status_code == 409  # one loan at a time


def test_database_protects_the_money_records(client, store):
    loan = disburse(client, approved(client)[0])
    with psycopg.connect(URL) as connection:
        for statement in ("UPDATE ledger_entries SET amount = 1", "DELETE FROM payments", "DELETE FROM loans"):
            with pytest.raises(psycopg.errors.RaiseException):
                with connection.transaction():
                    connection.execute(statement)
        with pytest.raises(psycopg.errors.RaiseException, match="balance"):
            with connection.transaction():
                connection.execute("INSERT INTO ledger_entries (txn_id, loan_id, account, amount) "
                                   "VALUES (%s, %s, 'cash', 5)", (uuid4(), loan))

    store.create_app_role("test-app-password")
    with psycopg.connect(URL) as connection:
        assert connection.execute(
            "SELECT has_table_privilege(%s, 'payments', 'INSERT'), has_table_privilege(%s, 'payments', 'DELETE')",
            (APP_ROLE, APP_ROLE)).fetchone() == (True, False)


def test_collections_notes(client):
    loan = disburse(client, approved(client)[0])
    notes = f"/v1/loans/{loan}/notes"
    assert client.post(notes, json={"kind": "promise", "note": "Will pay"}, headers=COL).status_code == 400  # needs a date
    assert client.post(notes, json={"kind": "promise", "note": "Will pay", "promised_on": "2030-01-04", "promised_amount": 1000}, headers=COL).status_code == 201
    assert client.post(f"/v1/loans/{uuid4()}/notes", json={"kind": "contact", "note": "x"}, headers=COL).status_code == 404
    saved = client.get(f"/v1/loans/{loan}").json()["notes"]
    assert [(n["kind"], n["recorded_by"], n["promised_on"]) for n in saved] == [("promise", "col", "2030-01-04")]


def test_each_role_can_only_do_its_own_work(client):
    assessment, applicant = approved(client)
    offer = client.post(f"/v1/assessments/{assessment}/offers", json=OFFER).json()["id"]
    accept = f"/v1/offers/{offer}/accept"
    references = {"agreement_reference": "AG", "disbursement_reference": str(uuid4())}
    assert offer in [o["id"] for o in client.get("/v1/offers", headers=FAY).json()]

    for who in (KEY, COL, AUDITOR, ADMIN):  # only finance releases money
        assert client.post(accept, json=references, headers=who).status_code == 403
    for who in (FAY, COL, AUDITOR, ADMIN):
        assert client.post(f"/v1/assessments/{assessment}/offers", json=OFFER, headers=who).status_code == 403
    loan = client.post(accept, json=references, headers=FAY).json()["loan_id"]
    assert offer not in [o["id"] for o in client.get("/v1/offers", headers=FAY).json()]

    money = {"amount": 100, "reference": str(uuid4())}
    for who in (KEY, COL, AUDITOR, ADMIN):
        assert client.post(f"/v1/loans/{loan}/payments", json=money, headers=who).status_code == 403
    assert client.get("/v1/loans", headers=AUDITOR).status_code == 200
    for path in ("/v1/loans", "/v1/assessments", f"/v1/loans/{loan}", "/v1/register.csv"):
        assert client.get(path, headers=ADMIN).status_code == 403  # no lending data for administrators
    assert client.get("/v1/staff", headers=KEY).status_code == 403


def test_approver_cannot_also_disburse(client, store):
    assessment, _ = approved(client)
    offer = client.post(f"/v1/assessments/{assessment}/offers", json=OFFER).json()["id"]
    with pytest.raises(Refused, match="did not decide"):  # even if their role later changes
        store.disburse(offer, "alice", "AG", str(uuid4()), [], date.today())


def test_administrator_can_disable_but_the_api_cannot_enable(client, store):
    name = f"u{uuid4().hex[:10]}"
    store.add_user(name, "not-a-real-hash", "finance")
    assert client.post(f"/v1/staff/{name}/disable", headers=ADMIN).status_code == 204
    assert client.post(f"/v1/staff/{name}/disable", headers=ADMIN).status_code == 404
    assert client.post("/v1/staff/root/disable", headers=ADMIN).status_code == 409
    assert not next(u for u in client.get("/v1/staff", headers=ADMIN).json() if u["username"] == name)["active"]

    store.create_app_role("test-app-password")
    with psycopg.connect(URL) as connection:
        connection.execute(f"SET ROLE {APP_ROLE}")
        with pytest.raises(psycopg.errors.RaiseException, match="command line"):
            with connection.transaction():
                connection.execute("UPDATE users SET active = true WHERE username = %s", (name,))
        for forbidden in ("UPDATE users SET username = 'other' WHERE username = %s",
                          "DELETE FROM users WHERE username = %s"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                with connection.transaction():
                    connection.execute(forbidden, (name,))
