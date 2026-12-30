import pytest
from fastapi.testclient import TestClient

from creditmind.api.app import create_app
from creditmind.api.limits import RateLimiter
from creditmind.auth import totp
from creditmind.auth.service import MAX_FAILURES, AuthService
from tests.unit.test_api import MemoryStore, service  # noqa: F401 (fixture)
from tests.unit.test_auth import BROWSER, PASSWORD, MemoryAccounts, sign_in

NEW_PASSWORD = "a different long passphrase"


class Clock:
    now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def accounts():
    store = MemoryAccounts()
    store.add("alice")
    return store


@pytest.fixture
def app(service, accounts, clock):  # noqa: F811
    return create_app(service, {"script": "k"}, MemoryStore(), AuthService(accounts, clock))


def browser(app):
    return TestClient(app, base_url="https://testserver")


@pytest.fixture
def client(app):
    signed_in = browser(app)
    sign_in(signed_in)
    signed_in.headers.update(BROWSER)
    return signed_in


def post(client, path, **body):
    return client.post(f"/v1/account/{path}", json=body)


def current_code(secret, clock, ahead=0):
    return totp.code_at(secret, int(clock.now // totp.STEP_SECONDS) + ahead)


def with_two_step(client, clock):
    secret = post(client, "two-step/setup", password=PASSWORD).json()["secret"]
    codes = post(client, "two-step/enable", code=current_code(secret, clock)).json()["recovery_codes"]
    clock.now += totp.STEP_SECONDS  # the code used to switch it on cannot be used again
    return secret, codes


def try_code(app, code):
    body = {"username": "alice", "password": PASSWORD, "code": code}
    return browser(app).post("/v1/session", json=body, headers=BROWSER)


def test_codes_match_the_published_standard():
    # RFC 6238 test vectors, last six of the eight digits
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    for moment, expected in [(59, "287082"), (1111111109, "081804"), (2000000000, "279037")]:
        assert totp.code_at(secret, moment // 30) == expected


def test_changing_the_password_ends_other_sessions(app, client):
    other = browser(app)
    sign_in(other)
    assert post(client, "password", current_password=PASSWORD, new_password=NEW_PASSWORD).status_code == 204
    assert client.get("/v1/session").status_code == 200
    assert other.get("/v1/session").status_code == 401
    assert sign_in(browser(app)).status_code == 401
    assert sign_in(browser(app), password=NEW_PASSWORD).status_code == 200


@pytest.mark.parametrize("current, new, message", [
    ("not my password!!", NEW_PASSWORD, "not right"),
    (PASSWORD, "short", "at least 12"),
    (PASSWORD, PASSWORD, "different"),
])
def test_password_change_is_refused(client, current, new, message):
    response = post(client, "password", current_password=current, new_password=new)
    assert response.status_code == 400
    assert message in response.json()["detail"]


def test_guessing_the_current_password_locks_the_account(client):
    for _ in range(MAX_FAILURES):
        post(client, "password", current_password="wrong wrong wrong", new_password=NEW_PASSWORD)
    assert post(client, "password", current_password=PASSWORD, new_password=NEW_PASSWORD).status_code == 400


def test_api_keys_cannot_change_accounts(app):
    response = browser(app).post("/v1/account/password", headers={"X-API-Key": "k"},
                                 json={"current_password": "x", "new_password": NEW_PASSWORD})
    assert response.status_code == 403


def test_two_step_sign_in(app, client, clock):
    setup = post(client, "two-step/setup", password=PASSWORD).json()
    assert setup["qr"].startswith("data:image/svg+xml;base64,")
    assert sign_in(browser(app)).status_code == 200  # not on until a code confirms it
    assert post(client, "two-step/enable", code="000000").status_code == 400

    codes = post(client, "two-step/enable", code=current_code(setup["secret"], clock)).json()
    assert len(codes["recovery_codes"]) == 8
    assert client.get("/v1/session").json()["two_step"] is True
    clock.now += totp.STEP_SECONDS

    asked = sign_in(browser(app))
    assert asked.status_code == 401 and asked.json()["code_required"] is True
    assert try_code(app, "000000").status_code == 401
    code = current_code(setup["secret"], clock)
    assert try_code(app, code).status_code == 200
    assert try_code(app, code).status_code == 401  # each code works once


def test_wrong_password_never_asks_for_a_code(app, client, clock):
    with_two_step(client, clock)
    response = sign_in(browser(app), password="wrong wrong wrong")
    assert "code_required" not in response.json()


def test_recovery_code_works_once(app, client, clock):
    _, codes = with_two_step(client, clock)
    assert try_code(app, codes[0].upper()).status_code == 200
    assert try_code(app, codes[0]).status_code == 401


def test_two_step_can_be_switched_off(app, client, clock):
    with_two_step(client, clock)
    assert post(client, "two-step/disable", password="wrong wrong wrong").status_code == 400
    assert post(client, "two-step/disable", password=PASSWORD).status_code == 204
    assert sign_in(browser(app)).status_code == 200


def test_sign_in_is_rate_limited(app):
    client = browser(app)
    codes = [sign_in(client, "nobody").status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]
    assert int(sign_in(client).headers["retry-after"]) > 0


def test_rate_limiter_recovers_and_separates_callers(clock):
    limiter = RateLimiter(2, 60, clock)
    assert [limiter.retry_after("a") for _ in range(3)] == [0, 0, 61]
    assert limiter.retry_after("b") == 0
    clock.now += 60
    assert limiter.retry_after("a") == 0


@pytest.fixture
def strict(service, accounts, clock):  # noqa: F811
    return create_app(service, {"script": "k"}, MemoryStore(), AuthService(accounts, clock), require_two_step=True)


def test_nothing_opens_until_two_step_is_set_up(strict, clock):
    client = TestClient(strict, base_url="https://testserver")
    sign_in(client)
    client.headers.update(BROWSER)
    refused = client.get("/v1/fields")
    assert refused.status_code == 403 and "two-step" in refused.json()["detail"]
    session = client.get("/v1/session").json()
    assert session["two_step_required"] and not session["two_step"]

    with_two_step(client, clock)
    assert client.get("/v1/fields").status_code == 200


def test_required_two_step_cannot_be_switched_off(strict, clock):
    client = TestClient(strict, base_url="https://testserver")
    sign_in(client)
    client.headers.update(BROWSER)
    with_two_step(client, clock)
    assert post(client, "two-step/disable", password=PASSWORD).status_code == 409
    assert client.get("/v1/session").json()["two_step"]


def test_scripts_with_api_keys_are_not_asked_for_a_code(strict):
    assert TestClient(strict).get("/v1/fields", headers={"X-API-Key": "k"}).status_code == 200
