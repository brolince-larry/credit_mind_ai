import pytest
from fastapi.testclient import TestClient

from creditmind.api.app import SESSION_COOKIE, create_app
from creditmind.auth import service as rules
from creditmind.auth.passwords import hash_password, verify_password
from creditmind.auth.service import AuthService
from tests.unit.test_api import MINIMAL, MemoryStore, service  # noqa: F401 (fixture)

PASSWORD = "correct horse battery"
BROWSER = {"X-CreditMind": "1"}


class MemoryAccounts:
    """Stands in for the account tables; the real queries have an integration test."""

    def __init__(self):
        self.minutes = 0  # tests move time forward
        self.users, self.sessions, self.events = {}, {}, []

    def add(self, name, role="officer"):
        self.users[name] = {"password_hash": hash_password(PASSWORD), "role": role,
                            "active": True, "failed": 0, "locked_until": None,
                            "totp_secret": None, "totp_enabled": False, "step": 0, "recovery": []}

    def register_attempt(self, name, max_failures, lock_minutes):
        user = self.users.get(name)
        if not user or not user["active"]:
            return None
        if user["locked_until"] is not None:
            if user["locked_until"] > self.minutes:
                return None
            user["failed"], user["locked_until"] = 0, None
        user["failed"] += 1
        if user["failed"] >= max_failures:
            user["locked_until"] = self.minutes + lock_minutes
        return user

    def clear_attempts(self, name):
        self.users[name] |= {"failed": 0, "locked_until": None}

    def create_session(self, token_hash, name, hours):
        self.sessions[token_hash] = {"name": name, "seen": self.minutes, "ends": self.minutes + hours * 60}

    def touch_session(self, token_hash, idle_minutes):
        s = self.sessions.get(token_hash)
        if not s or self.minutes >= s["ends"] or self.minutes - s["seen"] >= idle_minutes:
            return None
        user = self.users[s["name"]]
        s["seen"] = self.minutes
        found = {"username": s["name"], "role": user["role"], "totp_enabled": user["totp_enabled"]}
        return found if user["active"] else None

    def delete_other_sessions(self, name, keep):
        self.sessions = {k: v for k, v in self.sessions.items() if v["name"] != name or k == keep}

    def set_password(self, name, password_hash):
        self.users[name]["password_hash"] = password_hash

    def set_totp(self, name, secret, enabled, recovery):
        self.users[name] |= {"totp_secret": secret, "totp_enabled": enabled, "recovery": recovery, "step": 0}

    def pending_totp(self, name):
        user = self.users[name]
        return None if user["totp_enabled"] else user["totp_secret"]

    def use_totp_step(self, name, step):
        fresh = step > self.users[name]["step"]
        self.users[name]["step"] = max(step, self.users[name]["step"])
        return fresh

    def use_recovery_code(self, name, code_hash):
        codes = self.users[name]["recovery"]
        if code_hash not in codes:
            return False
        codes.remove(code_hash)
        return True

    def delete_session(self, token_hash):
        self.sessions.pop(token_hash, None)

    def record_event(self, name, event):
        self.events.append((name, event))


@pytest.fixture
def accounts():
    store = MemoryAccounts()
    store.add("alice")
    store.add("audrey", role="auditor")
    return store


@pytest.fixture
def client(service, accounts):  # noqa: F811
    app = create_app(service, {}, MemoryStore(), AuthService(accounts))
    return TestClient(app, base_url="https://testserver")


def sign_in(client, username="alice", password=PASSWORD, headers=BROWSER):
    return client.post("/v1/session", json={"username": username, "password": password}, headers=headers)


def test_passwords_are_salted_and_verified():
    first, second = hash_password(PASSWORD), hash_password(PASSWORD)
    assert first != second and PASSWORD not in first
    assert verify_password(PASSWORD, first)
    assert not verify_password("wrong password here", first)
    with pytest.raises(ValueError):
        hash_password("too short")


def test_signing_in_sets_a_protected_cookie(client):
    response = sign_in(client, " Alice ")
    assert response.json() == {"username": "alice", "role": "officer", "two_step": False, "two_step_required": False,
                               "must_change_password": False,
                               "permissions": ["approve_phone", "assess", "view"]}
    cookie = response.headers["set-cookie"].lower()
    for flag in ("httponly", "secure", "samesite=strict"):
        assert flag in cookie
    assert client.get("/v1/session").json()["username"] == "alice"


@pytest.mark.parametrize("username, password", [("alice", "wrong password here"), ("nobody", PASSWORD)])
def test_failures_look_the_same_and_are_recorded(client, accounts, username, password):
    response = sign_in(client, username, password)
    assert response.status_code == 401
    assert "locked or disabled" in response.json()["detail"]
    assert accounts.events == [(username, "sign_in_failed")]


def test_repeated_failures_lock_the_account_for_a_while(client, accounts):
    for _ in range(rules.MAX_FAILURES):
        sign_in(client, password="wrong password here")
    assert sign_in(client).status_code == 401  # even with the right password
    accounts.minutes += rules.LOCK_MINUTES
    assert sign_in(client).status_code == 200


@pytest.mark.parametrize("minutes", [rules.IDLE_MINUTES, rules.SESSION_HOURS * 60])
def test_sessions_expire(client, accounts, minutes):
    sign_in(client)
    accounts.minutes += minutes
    assert client.get("/v1/session").status_code == 401


def test_sign_out_ends_the_session_on_the_server(client):
    token = sign_in(client).cookies[SESSION_COOKIE]
    assert client.delete("/v1/session", headers=BROWSER).status_code == 204
    client.cookies.set(SESSION_COOKIE, token)  # as if a copy had been kept
    assert client.get("/v1/session").status_code == 401


def test_disabled_account_loses_access_at_once(client, accounts):
    sign_in(client)
    accounts.users["alice"]["active"] = False
    assert client.get("/v1/session").status_code == 401


def test_requests_from_another_site_are_refused(client):
    assert sign_in(client, headers={}).status_code == 403
    sign_in(client)
    assert client.post("/v1/assessments", json=MINIMAL).status_code == 403


def test_decisions_carry_the_signed_in_name(client):
    sign_in(client)
    created = client.post("/v1/assessments", json=MINIMAL, headers=BROWSER).json()
    saved = client.post(f"/v1/assessments/{created['assessment_id']}/decisions", headers=BROWSER,
                        json={"decision": "refer", "reason": "Check payslips"})
    assert saved.json()["decided_by"] == "alice"


def test_auditor_can_read_but_not_assess_or_decide(client):
    sign_in(client, "audrey")
    assert client.get("/v1/assessments").status_code == 200
    assert client.post("/v1/assessments", json=MINIMAL, headers=BROWSER).status_code == 403
    url = "/v1/assessments/00000000-0000-0000-0000-000000000000/decisions"
    assert client.post(url, json={"decision": "approve", "reason": "x"}, headers=BROWSER).status_code == 403


def test_without_accounts_sign_in_says_so(service):  # noqa: F811
    client = TestClient(create_app(service, {}, None))
    assert sign_in(client).status_code == 503
