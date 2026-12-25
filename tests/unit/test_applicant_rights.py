import pytest

from creditmind.decision.notice import build_notice, load_settings
from tests.unit.test_api import KEY, MINIMAL, client, post, service, store  # noqa: F401 (fixtures)

BOB = {"X-API-Key": "bob-key"}
EXPLANATION = "The instalment is too large for the income you showed us."
SETTINGS = {"lender": "L", "contact": "c@example.com", "review_days": 30, "example": False}


def assess(client, **change):
    return post(client, MINIMAL | change)


@pytest.fixture
def url(client):
    return f"/v1/assessments/{assess(client).json()['assessment_id']}"


def decide(client, url, headers=KEY, decision="decline"):
    return client.post(f"{url}/decisions", json={"decision": decision, "reason": "internal note"}, headers=headers)


def review(client, url):
    return client.post(f"{url}/reviews", json={"statement": "My income has changed"}, headers=KEY)


def notice(client, url, explanation=EXPLANATION):
    return client.post(f"{url}/notice", json={"explanation": explanation}, headers=KEY)


@pytest.mark.parametrize("reference", [None, "", "   "])
def test_nothing_is_assessed_without_consent(client, store, reference):
    body = {k: v for k, v in MINIMAL.items() if k != "consent_reference"}
    assert post(client, body if reference is None else body | {"consent_reference": reference}).status_code == 422
    assert store.records == {}


def test_consent_is_stored_beside_the_inputs_not_in_them(client, store):
    assess(client)
    [record] = store.records.values()
    assert record["consent_reference"] == "CF-1"
    assert "consent_reference" not in record["inputs"]


def test_withdrawn_consent_cannot_be_used_again(client, url):
    body = {"application_id": 7, "reference": "CF-1"}
    assert client.post("/v1/consents/withdraw", json=body, headers=KEY).status_code == 201
    assert assess(client).status_code == 409
    assert assess(client, consent_reference="CF-2").status_code == 200  # a new signed form
    unknown = body | {"reference": "CF-9"}
    assert client.post("/v1/consents/withdraw", json=unknown, headers=KEY).status_code == 404


def test_a_review_goes_to_a_different_officer(client, url):
    assert review(client, url).status_code == 409  # nothing decided yet
    decide(client, url)
    assert review(client, url).status_code == 201
    assert decide(client, url).status_code == 409
    assert notice(client, url).status_code == 409  # not while a review is open
    assert decide(client, url, BOB, "approve").status_code == 201


def test_notice_needs_a_decision_and_a_real_explanation(client, store, url):
    assert notice(client, url).status_code == 409
    decide(client, url)
    assert notice(client, url, "no").status_code == 422
    body = notice(client, url).json()
    assert body["outcome"] == "Your application was not approved."
    assert body["explanation"] == EXPLANATION
    assert body["flagged"] and "internal note" not in str(body)
    assert store.notices == [("alice", body)]


def test_notice_wording():
    record = {"application_id": 7, "decisions": [{"decision": "decline"}], "result": {
        "checks": [{"check": "model_risk", "status": "review"}, {"check": "minimum_age", "status": "pass"}],
        "explanation": {"increases_risk": [{"feature": f"EXT_SOURCE_{i}", "label": "x"} for i in (1, 3)]
                        + [{"feature": "FLAG_PHONE", "label": "Home phone given"}]}}}
    flagged = build_notice(record, EXPLANATION, SETTINGS)["flagged"]
    assert len(flagged) == 3  # the two outside scores are said once
    assert flagged[-1] == "Information about home phone given raised the estimated risk."
    record["decisions"] = [{"decision": "approve"}]
    assert build_notice(record, EXPLANATION, SETTINGS)["flagged"] == []


def test_notice_settings_must_be_complete(tmp_path):
    path = tmp_path / "notice.toml"
    path.write_text('lender = "L"')
    with pytest.raises(ValueError):
        load_settings(path)
