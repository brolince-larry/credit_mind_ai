"""The dashboard through the API and a real database."""
from test_lending_flow import ADMIN, AUDITOR, approved, client, disburse, pytestmark, store  # noqa: F401


def test_dashboard_and_badges(client):  # noqa: F811
    before = client.get("/v1/dashboard").json()
    disburse(client, approved(client)[0])
    after = client.get("/v1/dashboard", headers=AUDITOR).json()
    for name, step in (("applications", 1), ("approved", 1), ("disbursed", 1_700_000)):
        assert after["kpis"][name]["value"] == before["kpis"][name]["value"] + step, name
    assert after["system"] == {"model_version": "unversioned", "mpesa": "off"}
    assert after["recent"][0]["decision"] == "approve" and len(after["trend"]) == 6
    assert set(client.get("/v1/badges").json()) == {"awaiting", "reviews", "overdue", "phones"}
    assert client.get("/v1/dashboard", headers=ADMIN).status_code == 403
    assert client.get("/v1/badges", headers=ADMIN).status_code == 403
    assert client.get("/v1/dashboard?days=1").status_code == 422
