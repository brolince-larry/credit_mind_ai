"""Runs against a real, disposable database. Skipped unless one is named."""
import os
from uuid import uuid4

import pytest

from creditmind.storage.postgres import PostgresStore, StorageError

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
