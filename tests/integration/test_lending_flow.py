"""The whole lending journey through the API and a real database."""
import os
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from creditmind.api.app import create_app
from creditmind.storage.postgres import APP_ROLE, PostgresStore, Refused

URL = os.environ.get("CREDITMIND_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="CREDITMIND_TEST_DATABASE_URL is not set")
KEY = {"X-API-Key": "k"}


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
    return TestClient(create_app(StubService(), {"alice": "k"}, store), headers=KEY)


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
                           json={"agreement_reference": "AG-1", "disbursement_reference": str(uuid4())})
    assert accepted.status_code == 201, accepted.text
    return accepted.json()["loan_id"]


def test_offer_disburse_pay_and_reverse(client, store):
    assessment, applicant = approved(client)
    before = store.trial_balance()
    loan = disburse(client, assessment)
    reference = str(uuid4())
    body = {"amount": 500_000, "reference": reference}

    paid = client.post(f"/v1/loans/{loan}/payments", json=body).json()
    again = client.post(f"/v1/loans/{loan}/payments", json=body).json()
    assert not paid["duplicate"] and again["duplicate"] and again["id"] == paid["id"]
    assert client.get(f"/v1/loans/{loan}").json()["paid"] == 500_000
    assert client.post(f"/v1/loans/{loan}/payments", json=body | {"amount": 1}).status_code == 409
    too_much = {"amount": 99_000_000, "reference": str(uuid4())}
    assert client.post(f"/v1/loans/{loan}/payments", json=too_much).status_code == 409

    reverse = f"/v1/payments/{paid['id']}/reversals"
    assert client.post(reverse, json={"reason": "wrong loan"}).status_code == 201
    assert client.post(reverse, json={"reason": "wrong loan"}).status_code == 409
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
    assert client.post(notes, json={"kind": "promise", "note": "Will pay"}).status_code == 400  # needs a date
    assert client.post(notes, json={"kind": "promise", "note": "Will pay", "promised_on": "2030-01-04"}).status_code == 201
    assert client.post(f"/v1/loans/{uuid4()}/notes", json={"kind": "contact", "note": "x"}).status_code == 404
    saved = client.get(f"/v1/loans/{loan}").json()["notes"]
    assert [(n["kind"], n["recorded_by"], n["promised_on"]) for n in saved] == [("promise", "alice", "2030-01-04")]
