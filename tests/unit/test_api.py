from uuid import uuid4

import numpy as np
import pytest
from fastapi.testclient import TestClient

from creditmind.api.app import create_app, parse_api_keys
from creditmind.data.transformation.cleaner import clean_application, fit_medians
from creditmind.decision.assessment import AssessmentService
from creditmind.features.engineering import build_features
from creditmind.models.default_prediction.schema import FeatureSchema
from creditmind.policy.engine import Policy
from creditmind.scoring.service import ScoringService
from creditmind.storage.postgres import Refused, StorageError

KEY = {"X-API-Key": "test-key"}
USERS = {"alice": "test-key", "bob": "bob-key"}
MINIMAL = {"SK_ID_CURR": 7, "AMT_INCOME_TOTAL": 100_000, "AMT_CREDIT": 200_000, "DAYS_BIRTH": -12_000,
           "consent_reference": "CF-1"}


class StubModel:
    def predict(self, X, pred_contrib):
        return np.zeros((len(X), X.shape[1] + 1))

    def predict_proba(self, X):
        return np.tile([0.9, 0.1], (len(X), 1))


@pytest.fixture
def service(raw_applications):
    features, _ = build_features(clean_application(raw_applications)[0])
    scoring = ScoringService(StubModel(), FeatureSchema.fit(features.drop("CODE_GENDER")),
                             fit_medians(raw_applications))
    policy = Policy("test", False, {
        "max_instalment_to_income": 0.35, "max_credit_to_income": 8.0,
        "max_credit_to_goods": 1.3, "min_age": 18, "min_external_scores": 2,
        "max_probability_of_default": 0.20,
    })
    return AssessmentService(scoring, policy)


class MemoryStore:
    """Stands in for PostgreSQL, which has its own integration test."""

    def __init__(self):
        self.records = {}
        self.withdrawn, self.notices = set(), []

    def save_assessment(self, actor, inputs, result, consent_reference=None):
        if (inputs["SK_ID_CURR"], consent_reference) in self.withdrawn:
            raise Refused("Consent under that reference was withdrawn.")
        key = uuid4()
        self.records[key] = {"created_by": actor, "application_id": inputs["SK_ID_CURR"], "inputs": inputs,
                             "result": result, "decisions": [], "consent_reference": consent_reference,
                             "review_open": False, "outcomes": []}
        return str(key)

    def get_assessment(self, key):
        return self.records.get(key)

    def withdraw_consent(self, application_id, reference, actor):
        given = any(r["application_id"] == application_id and r["consent_reference"] == reference
                    for r in self.records.values())
        if given:
            self.withdrawn.add((application_id, reference))
        return given

    def request_review(self, key, actor, statement):
        record = self.records.get(key)
        if record is None:
            return False
        if not record["decisions"]:
            raise Refused("There is no decision to review yet.")
        record["review_open"] = True
        return True

    def save_outcome(self, key, actor, outcome):
        record = self.records.get(key)
        if record is None:
            return False
        if not record["decisions"] or record["decisions"][-1]["decision"] != "approve":
            raise Refused("Only an approved loan has a repayment outcome.")
        record["outcomes"].append(outcome)
        return True

    def outcome_records(self):
        return [{"outcome": r["outcomes"][-1], "probability": r["result"]["model"]["probability_of_default"]}
                for r in self.records.values() if r["outcomes"]]

    def monitoring_records(self, version, days):
        return [{"inputs": r["inputs"], "result": r["result"], "decision": None} for r in self.records.values()]

    def register(self):
        return [{"application_id": r["application_id"], "assessed_by": r["created_by"], "status": "=1+1"}
                for r in self.records.values()]

    def save_notice(self, key, actor, content):
        self.notices.append((actor, content))

    def list_assessments(self, limit, awaiting=False, application_id=None, review=False):
        self.asked = (limit, awaiting, application_id, review)
        newest = list(self.records.items())[::-1][:limit]
        return [{"id": str(key), "status": r["result"]["status"]} for key, r in newest]

    def overview(self, days):
        return {"assessed": len(self.records)}

    def save_decision(self, key, actor, decision, reason):
        record = self.records.get(key)
        if record is None:
            return None
        if record["review_open"]:
            if any(d["decided_by"] == actor for d in record["decisions"]):
                raise Refused("A review was requested. Someone else must decide it.")
            record["review_open"] = False
        saved = {"decided_by": actor, "decision": decision, "reason": reason}
        self.records[key]["decisions"].append(saved)
        return saved


class BrokenStore(MemoryStore):
    def save_assessment(self, actor, inputs, result, consent_reference=None):
        raise StorageError("connection refused")


@pytest.fixture
def store():
    return MemoryStore()


@pytest.fixture
def client(service, store):
    return TestClient(create_app(service, USERS, store))


def post(client, body, headers=KEY):
    return client.post("/v1/assessments", json=body, headers=headers)


def test_health_needs_no_key(client):
    assert client.get("/health").json() == {"status": "ok"}


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "wrong"}])
def test_bad_key_is_refused(client, headers):
    assert post(client, MINIMAL, headers).status_code == 401  # no accounts configured here either


def test_without_a_configured_key_nothing_is_assessed(service):
    assert post(TestClient(create_app(service, {}, MemoryStore())), MINIMAL).status_code == 503


def test_sparse_application_is_scored_with_warnings(client):
    response = post(client, MINIMAL)
    assert response.status_code == 200
    body = response.json()
    assert body["application_id"] == 7
    assert body["model"]["probability_of_default"] == pytest.approx(0.1)
    assert body["status"] == "needs_review"  # no instalment, no external scores
    assert any("inputs were provided" in w for w in body["warnings"])


@pytest.mark.parametrize("change, field", [
    ({"AMT_INCOM": 1}, "AMT_INCOM"),
    ({"CODE_GENDER": "F"}, "CODE_GENDER"),
    ({"AMT_CREDIT": "200000"}, "AMT_CREDIT"),
    ({"AMT_CREDIT": -5}, "AMT_CREDIT"),
    ({"DAYS_BIRTH": 12_000}, "DAYS_BIRTH"),
])
def test_invalid_requests_are_rejected_without_echoing_data(client, change, field):
    response = post(client, MINIMAL | change)
    assert response.status_code == 422
    assert response.json()["detail"][0]["field"] == field
    assert "input" not in response.json()["detail"][0]


def test_required_field(client):
    body = {k: v for k, v in MINIMAL.items() if k != "AMT_INCOME_TOTAL"}
    assert post(client, body).status_code == 422


def test_gender_is_not_an_accepted_field(client):
    assert "CODE_GENDER" not in client.get("/v1/fields", headers=KEY).json()


def test_every_assessment_is_recorded_with_the_user(client, store):
    body = post(client, MINIMAL, {"X-API-Key": "bob-key"}).json()
    record = client.get(f"/v1/assessments/{body['assessment_id']}", headers=KEY).json()
    assert record["created_by"] == "bob"
    assert record["inputs"]["AMT_CREDIT"] == 200_000
    assert record["result"]["status"] == body["status"]


@pytest.mark.parametrize("broken", [None, BrokenStore()])
def test_nothing_is_returned_if_it_cannot_be_recorded(service, broken):
    response = post(TestClient(create_app(service, USERS, broken)), MINIMAL)
    assert response.status_code == 503
    assert "model" not in response.json()


def test_decision_is_recorded_under_the_key_owner(client):
    url = f"/v1/assessments/{post(client, MINIMAL).json()['assessment_id']}/decisions"
    saved = client.post(url, json={"decision": "refer", "reason": "Check payslips"}, headers=KEY)
    assert saved.status_code == 201
    assert saved.json()["decided_by"] == "alice"


@pytest.mark.parametrize("body", [
    {"decision": "maybe", "reason": "x"},
    {"decision": "approve", "reason": "   "},
    {"decision": "approve", "reason": "x", "decided_by": "bob"},
])
def test_bad_decisions_are_rejected(client, body):
    url = f"/v1/assessments/{uuid4()}/decisions"
    assert client.post(url, json=body, headers=KEY).status_code == 422


def test_decision_on_unknown_assessment(client):
    url = f"/v1/assessments/{uuid4()}/decisions"
    assert client.post(url, json={"decision": "approve", "reason": "x"}, headers=KEY).status_code == 404


def test_api_key_settings():
    assert parse_api_keys("alice:a1, bob:b2", "dev") == {"alice": "a1", "bob": "b2", "local-dev": "dev"}
    for bad in ["alice", "alice:same,bob:same"]:
        with pytest.raises(ValueError):
            parse_api_keys(bad, None)


def test_recent_assessments_newest_first(client):
    first = post(client, MINIMAL).json()["assessment_id"]
    second = post(client, MINIMAL).json()["assessment_id"]
    listed = client.get("/v1/assessments?limit=2", headers=KEY).json()
    assert [r["id"] for r in listed] == [second, first]
    assert client.get("/v1/assessments").status_code == 401
    assert client.get("/v1/assessments?limit=0", headers=KEY).status_code == 422


def test_queue_filters_reach_the_store(client, store):
    client.get("/v1/assessments?awaiting=true&application_id=7&limit=10", headers=KEY)
    assert store.asked == (10, True, 7, False)
    assert client.get("/v1/assessments?application_id=abc", headers=KEY).status_code == 422


def test_overview_needs_sign_in(client):
    post(client, MINIMAL)
    assert client.get("/v1/overview", headers=KEY).json() == {"days": 30, "assessed": 1}
    assert client.get("/v1/overview").status_code == 401
    assert client.get("/v1/overview?days=0", headers=KEY).status_code == 422
