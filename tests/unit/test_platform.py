from uuid import uuid4

from creditmind.monitoring import outcomes
from tests.unit.test_api import KEY, MINIMAL, client, post, service, store  # noqa: F401 (fixtures)


def assessed(client):
    return f"/v1/assessments/{post(client, MINIMAL).json()['assessment_id']}"


def set_outcome(client, url, value="repaid"):
    return client.post(f"{url}/outcome", json={"outcome": value}, headers=KEY)


def test_outcomes_are_only_for_approved_loans(client):
    url = assessed(client)
    assert set_outcome(client, url).status_code == 409
    client.post(f"{url}/decisions", json={"decision": "approve", "reason": "ok"}, headers=KEY)
    assert set_outcome(client, url, "late").status_code == 201
    assert set_outcome(client, url, "lost").status_code == 422
    assert set_outcome(client, f"/v1/assessments/{uuid4()}").status_code == 404
    report = client.get("/v1/monitoring", headers=KEY).json()
    assert report["drift"] is None  # no reference was given to this app
    assert report["outcomes"]["loans"] == 1
    assert report["outcomes"]["bands"][2] == {"band": "10% to 20%", "loans": 1, "bad": 1, "predicted": 0.1}


def test_monitoring_and_register_need_sign_in(client):
    assert client.get("/v1/monitoring").status_code == 401
    assert client.get("/v1/register.csv").status_code == 401


def test_register_cannot_inject_spreadsheet_formulas(client):
    assessed(client)
    response = client.get("/v1/register.csv", headers=KEY)
    assert response.headers["content-type"].startswith("text/csv")
    header, row = response.text.splitlines()
    assert header.startswith("application_id,assessed_at")
    assert "'=1+1" in row and "AMT_INCOME" not in response.text


def test_no_accuracy_figure_until_there_is_enough_evidence():
    few = [{"probability": 0.1, "outcome": "repaid"}] * 299 + [{"probability": 0.5, "outcome": "late"}]
    assert outcomes.summarise(few)["auc"] is None
    enough = [{"probability": 0.1, "outcome": "repaid"}] * 300 + [{"probability": 0.5, "outcome": "defaulted"}] * 30
    assert outcomes.summarise(enough)["auc"] == 1.0
    assert outcomes.summarise([{"probability": None, "outcome": "repaid"}])["loans"] == 1
