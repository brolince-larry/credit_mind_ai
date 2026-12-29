"""Managing staff, and what each person did, through the API and a real database."""
import secrets

from fastapi.testclient import TestClient

from test_lending_flow import ADMIN, AUDITOR, StubService, approved, client, disburse, pytestmark, store  # noqa: F401

from creditmind.api.app import create_app
from creditmind.auth.service import AuthService

BROWSER = {"X-CreditMind": "1"}
TEMPORARY, OWN = "temporary passphrase 1", "my own passphrase 2"


def name() -> str:
    return f"staff-{secrets.token_hex(5)}"


def create(client, username, role="officer"):  # noqa: F811
    return client.post("/v1/staff", headers=ADMIN,
                       json={"username": username, "role": role, "password": TEMPORARY})


def browser(store):  # noqa: F811
    """The same API with accounts, used as a person would."""
    app = create_app(StubService(), {}, store, AuthService(store))
    return TestClient(app, base_url="https://testserver", headers=BROWSER)


def test_only_an_administrator_manages_staff(client):  # noqa: F811
    new = {"username": name(), "role": "officer", "password": TEMPORARY}
    for headers in (None, AUDITOR):
        assert client.post("/v1/staff", headers=headers, json=new).status_code == 403
        assert client.get("/v1/staff-performance", headers=headers).status_code == 403
        assert client.get("/v1/staff/root/record", headers=headers).status_code == 403
        assert client.delete("/v1/staff/root", headers=headers).status_code == 403
        assert client.post("/v1/staff/root/role", headers=headers, json={"role": "admin"}).status_code == 403


def test_create_change_role_and_delete(client):  # noqa: F811
    who = name()
    assert create(client, who).status_code == 201
    assert create(client, who).status_code == 409
    assert create(client, "Not A Name").status_code == 422
    short = {"username": name(), "role": "officer", "password": "short"}
    assert client.post("/v1/staff", headers=ADMIN, json=short).status_code == 400

    def account():
        return next(u for u in client.get("/v1/staff", headers=ADMIN).json() if u["username"] == who)

    assert client.post(f"/v1/staff/{who}/role", headers=ADMIN, json={"role": "finance"}).status_code == 204
    assert account()["role"] == "finance"
    assert client.delete(f"/v1/staff/{who}", headers=ADMIN).status_code == 204
    assert account()["removed"] and not account()["active"]
    assert client.delete(f"/v1/staff/{who}", headers=ADMIN).status_code == 404
    assert client.post(f"/v1/staff/{who}/role", headers=ADMIN, json={"role": "admin"}).status_code == 404
    assert create(client, who).status_code == 409  # the name is never reused

    assert client.delete("/v1/staff/root", headers=ADMIN).status_code == 409
    assert client.post("/v1/staff/root/role", headers=ADMIN, json={"role": "officer"}).status_code == 409


def test_a_new_person_chooses_their_own_password_first(client, store):  # noqa: F811
    who = name()
    create(client, who)
    person = browser(store)
    signed_in = person.post("/v1/session", json={"username": who, "password": TEMPORARY})
    assert signed_in.json()["must_change_password"]
    assert person.get("/v1/badges").status_code == 403
    change = {"current_password": TEMPORARY, "new_password": OWN}
    assert person.post("/v1/account/password", json=change).status_code == 204
    assert not person.get("/v1/session").json()["must_change_password"]
    assert person.get("/v1/badges").status_code == 200


def test_a_record_of_what_each_person_did(client):  # noqa: F811
    # the key users of the test API stand in for staff; their actions are recorded by name
    who = client.get("/v1/session").json()["username"]
    client.post("/v1/staff", headers=ADMIN, json={"username": who, "role": "officer", "password": TEMPORARY})

    def figures():
        return client.get(f"/v1/staff/{who}/record", headers=ADMIN).json()

    before = figures()
    disburse(client, approved(client)[0])
    after = figures()
    assert after["counts"]["assessed"] == before["counts"]["assessed"] + 1
    assert after["decisions"]["approve"] == before["decisions"]["approve"] + 1
    assert after["loans"]["total"] == before["loans"]["total"] + 1
    assert after["loans"]["on_track"] == before["loans"]["on_track"] + 1
    assert after["history_total"] > before["history_total"] and len(after["monthly"]) == 6
    assert set(after["history"][0]) == {"at", "action", "application_id", "detail"}  # no names or phones
    listed = client.get("/v1/staff-performance", headers=ADMIN).json()["people"]
    assert next(p for p in listed if p["username"] == who)["loans"] == after["loans"]
    assert client.get("/v1/staff/nobody-here/record", headers=ADMIN).status_code == 404
