"""Runs against a real, disposable database. Skipped unless one is named."""
import os
import time
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import pytest

from creditmind.auth import totp
from creditmind.auth.passwords import hash_password
from creditmind.auth.service import MAX_FAILURES, AuthService, CodeRequired
from creditmind.storage.postgres import APP_ROLE, PostgresStore, StorageError

URL = os.environ.get("CREDITMIND_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="CREDITMIND_TEST_DATABASE_URL is not set")

RESULT = {"model_version": "m@1", "policy_version": "p-1", "policy_sha256": "abc",
          "status": "needs_review"}


@pytest.fixture(scope="module")
def store():
    store = PostgresStore(URL)
    store.create_tables()
    store.create_tables()  # running setup twice must be harmless
    return store


@pytest.fixture
def saved(store):
    return store.save_assessment("alice", {"SK_ID_CURR": 1, "AMT_CREDIT": None}, RESULT)


def test_assessment_and_decision_history(store, saved):
    store.save_decision(saved, "alice", "refer", "Check payslips")
    store.save_decision(saved, "bob", "approve", "Payslips verified")
    record = store.get_assessment(saved)
    assert record["inputs"] == {"SK_ID_CURR": 1, "AMT_CREDIT": None}
    assert record["result"] == RESULT
    assert [d["decided_by"] for d in record["decisions"]] == ["alice", "bob"]


def test_unknown_assessment(store):
    assert store.get_assessment(uuid4()) is None
    assert store.save_decision(uuid4(), "alice", "approve", "x") is None


@pytest.mark.parametrize("statement", [
    "UPDATE assessments SET status = 'no_policy_issues'",
    "DELETE FROM assessments",
    "UPDATE decisions SET decision = 'approve'",
    "DELETE FROM decisions",
    "TRUNCATE assessments, decisions",
])
def test_records_cannot_be_changed_or_removed(store, saved, statement):
    with pytest.raises(StorageError, match="cannot be changed"):
        store._run(lambda c: c.execute(statement))


def test_database_rejects_an_empty_reason(store, saved):
    with pytest.raises(StorageError):
        store.save_decision(saved, "alice", "approve", "  ")


def test_unreachable_database():
    with pytest.raises(StorageError):
        PostgresStore("postgresql://nobody@127.0.0.1:1/none").create_tables()


def test_recent_list_shows_latest_decision_without_inputs(store, saved):
    store.save_decision(saved, "alice", "refer", "first")
    store.save_decision(saved, "alice", "decline", "second")
    newest = store.list_assessments(1)[0]
    assert str(newest["id"]) == saved
    assert newest["decision"] == "decline"
    assert "inputs" not in newest


def test_monitoring_takes_the_latest_assessment_per_application(store):
    version = f"monitor@{uuid4()}"
    for status in ("needs_review", "no_policy_issues"):
        newest = store.save_assessment("alice", {"SK_ID_CURR": 7}, RESULT | {"model_version": version, "status": status})
    store.save_decision(newest, "alice", "approve", "ok")
    [record] = store.monitoring_records(version, days=1)
    assert record["result"]["status"] == "no_policy_issues"
    assert record["decision"] == "approve"


@pytest.fixture
def account(store):
    name = f"user-{uuid4().hex[:8]}"
    assert store.add_user(name, hash_password("correct horse battery"), "officer")
    return name


def test_sign_in_lockout_and_sessions(store, account):
    auth = AuthService(store)
    token, user = auth.sign_in(account, "correct horse battery")
    assert auth.user_for(token) == user

    for _ in range(MAX_FAILURES):
        assert auth.sign_in(account, "wrong password here") is None
    assert auth.sign_in(account, "correct horse battery") is None  # locked

    assert store.change_user(account, active=True)  # unlocks and ends sessions
    assert auth.user_for(token) is None
    token, _ = auth.sign_in(account, "correct horse battery")
    auth.sign_out(token)
    assert auth.user_for(token) is None


def test_names_are_unique(store, account):
    assert not store.add_user(account, "x", "officer")


def test_the_api_login_cannot_tamper(store, account):
    store.create_app_role("integration-test-only")
    parts = urlsplit(URL)
    host = parts.netloc.rpartition("@")[2]
    limited = PostgresStore(urlunsplit(parts._replace(netloc=f"{APP_ROLE}:integration-test-only@{host}")))

    token, _ = AuthService(limited).sign_in(account, "correct horse battery")
    assert AuthService(limited).user_for(token)
    assert limited.save_assessment(account, {"SK_ID_CURR": 1}, RESULT)

    for statement in [
        "DELETE FROM assessments",
        "ALTER TABLE assessments DISABLE TRIGGER assessments_append_only",
        "DROP TABLE decisions",
        "UPDATE users SET active = true",
        "UPDATE users SET role = 'officer'",
        "DELETE FROM auth_events",
    ]:
        with pytest.raises(StorageError, match="permission denied|must be owner"):
            limited._run(lambda c: c.execute(statement))


def test_work_queue_and_overview_count_each_application_once(store):
    application = uuid4().int % 10**12
    before = store.overview(1)
    scored = RESULT | {"model": {"probability_of_default": 0.3}}
    first = store.save_assessment("alice", {"SK_ID_CURR": application}, scored)
    store.save_decision(first, "alice", "approve", "ok")
    assert store.list_assessments(awaiting=True, application_id=application) == []

    second = store.save_assessment("alice", {"SK_ID_CURR": application}, scored)  # assessed again
    [waiting] = store.list_assessments(awaiting=True, application_id=application)
    assert str(waiting["id"]) == second
    assert len(store.list_assessments(application_id=application)) == 2
    after = store.overview(1)
    for name in ("assessed", "awaiting", "awaiting_review", "needs_review", "from_20"):
        assert after[name] - before[name] == 1, name
    assert after["approve"] == before["approve"]


def test_two_step_and_password_change_in_the_database(store, account):
    now = [time.time()]
    auth = AuthService(store, lambda: now[0])
    token, user = auth.sign_in(account, "correct horse battery")
    other, _ = auth.sign_in(account, "correct horse battery")

    secret = auth.start_two_step(user, "correct horse battery")
    codes = auth.enable_two_step(user, token, totp.code_at(secret, int(now[0] // 30)))
    assert auth.user_for(other) is None and auth.user_for(token).two_step

    with pytest.raises(CodeRequired):
        auth.sign_in(account, "correct horse battery")
    now[0] += 30
    code = totp.code_at(secret, int(now[0] // 30))
    assert auth.sign_in(account, "correct horse battery", code)
    assert auth.sign_in(account, "correct horse battery", code) is None  # replay
    assert auth.sign_in(account, "correct horse battery", codes[0])
    assert auth.sign_in(account, "correct horse battery", codes[0]) is None

    assert auth.change_password(auth.user_for(token), token, "correct horse battery", "another long passphrase")
    assert store.reset_two_step(account)
    assert auth.sign_in(account, "another long passphrase")
