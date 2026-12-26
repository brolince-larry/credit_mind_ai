"""Identity checks and the rule that money waits for them."""
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient

from creditmind.api.app import create_app

from test_lending_flow import (ADMIN, AUDITOR, FAY, KEY, KEYS, OFFER, URL, StubService, approved,  # noqa: F401
                               pytestmark, store)


def build(store, **kwargs) -> TestClient:  # noqa: F811
    return TestClient(create_app(StubService(), KEYS, store, **kwargs), headers=KEY)


def number() -> str:
    return str(uuid4().int % 10**8).zfill(8)


def customer(client, name="Amina Otieno") -> tuple[str, int]:
    assessment, _ = approved(client)
    application = client.get(f"/v1/assessments/{assessment}").json()["application_id"]
    client.post(f"/v1/customers/{application}/details", json={"full_name": name, "phone": "0712345678"})
    return assessment, application


def check(client, application, **changes):
    body = {"outcome": "verified", "document": "national_id", "number": number(), "seen_in_person": True} | changes
    return client.post(f"/v1/customers/{application}/identity", json=body)


def test_disbursement_waits_for_a_verified_id(store):  # noqa: F811
    client = build(store, id_key="test-key", require_id=True)
    assessment, application = customer(client)
    offer = client.post(f"/v1/assessments/{assessment}/offers", json=OFFER).json()["id"]
    body = {"agreement_reference": "AG", "disbursement_reference": str(uuid4())}
    accept = f"/v1/offers/{offer}/accept"
    assert client.post(accept, json=body, headers=FAY).status_code == 409

    assert check(client, application).json() == {"status": "verified"}
    client.post(f"/v1/customers/{application}/details", json={"full_name": "Another Name", "phone": "0712345678"})
    assert client.post(accept, json=body, headers=FAY).status_code == 409  # the name is no longer the one checked
    assert check(client, application).status_code == 201
    assert client.post(accept, json=body, headers=FAY).status_code == 201


def test_one_id_serves_one_customer_and_is_not_stored(store):  # noqa: F811
    client = build(store, id_key="test-key")
    _, first = customer(client)
    _, second = customer(client, "Brian Kip")
    document = number()
    assert check(client, first, number=document).status_code == 201
    repeat = check(client, second, number=f"{document[:4]} {document[4:]}")
    assert repeat.status_code == 409 and str(first) in repeat.json()["detail"]

    page = client.get(f"/v1/customers/{first}", headers=AUDITOR).json()
    assert page["identity"]["status"] == "verified"
    assert page["identity"]["check"]["number_last4"] == document[-4:]
    with psycopg.connect(URL) as connection:
        row = connection.execute("SELECT * FROM identity_checks WHERE application_id = %s", (first,)).fetchone()
    assert not any(document in str(value) for value in row)


def test_who_may_check_and_what_is_required(store):  # noqa: F811
    client = build(store, id_key="test-key")
    _, application = customer(client)
    path = f"/v1/customers/{application}/identity"
    body = {"outcome": "verified", "document": "passport", "number": "A1234567", "seen_in_person": True}
    for who in (AUDITOR, FAY, ADMIN):
        assert client.post(path, json=body, headers=who).status_code == 403
    assert client.post(path, json=body | {"seen_in_person": False}).status_code == 400
    assert client.post(path, json=body | {"outcome": "rejected"}).status_code == 400  # needs a reason
    assert client.post(path, json=body | {"number": "!!!!!!"}).status_code == 400
    assert check(client, application, outcome="rejected", note="Photo does not match").json() == {"status": "rejected"}

    unnamed, _ = approved(client)
    nameless = client.get(f"/v1/assessments/{unnamed}").json()["application_id"]
    assert check(client, nameless).status_code == 409
    assert check(build(store), application).status_code == 503  # no key set


def test_erasure_removes_the_check(store):  # noqa: F811
    client = build(store, id_key="test-key")
    _, application = customer(client)
    check(client, application)
    store.erase_application(application, "request")
    assert client.get(f"/v1/customers/{application}").json()["identity"]["status"] == "not_checked"
