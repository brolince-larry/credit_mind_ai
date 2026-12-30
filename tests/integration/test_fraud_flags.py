"""Fraud flags through the API and a real database."""
from uuid import uuid4

from fastapi.testclient import TestClient

from test_lending_flow import (ADMIN, AUDITOR, COL, FAY, KEYS, StubService, approved, pytestmark,  # noqa: F401
                               store)

from creditmind.api.app import create_app


def test_a_shared_id_is_flagged_and_reviewed_by_someone_else(store):  # noqa: F811
    client = TestClient(create_app(StubService(), KEYS, store, id_key="test-id-key"), headers={"X-API-Key": "k"})
    document, numbers = uuid4().hex[:12], []
    for name in ("Fraud Test One", "Fraud Test Two"):
        _, applicant = approved(client)
        numbers.append(applicant)
        phone = f"07{uuid4().int % 10**8:08d}"
        client.post(f"/v1/customers/{applicant}/details", json={"full_name": name, "phone": phone}).raise_for_status()
        response = client.post(f"/v1/customers/{applicant}/identity", json={
            "outcome": "verified", "document": "national_id", "number": document, "seen_in_person": True})
        assert response.status_code == (201 if len(numbers) == 1 else 409), response.text  # the second is refused

    def flag():
        found = client.get("/v1/fraud", headers=AUDITOR).json()
        return next(f for f in found if {c["application_id"] for c in f["customers"]} == set(numbers))

    for headers in (None, COL, ADMIN):  # officers, collections and administrators do not see flags
        assert client.get("/v1/fraud", headers=headers).status_code == 403
    first = flag()
    assert first["severity"] == "high" and first["review"] is None and not first["own"]
    before = client.get("/v1/badges", headers=AUDITOR).json()["fraud"]
    assert "fraud" not in client.get("/v1/badges").json()

    url = f"/v1/fraud/{first['key']}/review"
    assert client.post(url, headers=AUDITOR, json={"verdict": "confirmed", "note": " "}).status_code == 422
    done = client.post(url, headers=AUDITOR, json={"verdict": "confirmed", "note": "Same card, two names"})
    assert done.status_code == 201
    assert flag()["review"]["verdict"] == "confirmed"
    assert client.get("/v1/badges", headers=AUDITOR).json()["fraud"] == before - 1
    assert client.post("/v1/fraud/nothing/review", headers=FAY,
                       json={"verdict": "dismissed", "note": "checked"}).status_code == 404


def test_nobody_reviews_their_own_work(store):  # noqa: F811
    client = TestClient(create_app(StubService(), KEYS, store), headers={"X-API-Key": "k"})
    flag = {"key": "quick_reversal-test", "staff": ["fay"], "customers": [], "review": None}
    store.fraud_flags = lambda: [flag]
    try:
        response = client.post("/v1/fraud/quick_reversal-test/review", headers=FAY,
                               json={"verdict": "dismissed", "note": "fine"})
        assert response.status_code == 409
    finally:
        del store.fraud_flags
