"""Migrations and backup/restore against a real, disposable database."""
import os
from uuid import uuid4

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

from creditmind.ops import backup, crypto, health
from creditmind.ops.database import login_problems, set_env_value
from creditmind.ops.logs import add_request_logging
from creditmind.storage import migrate
from creditmind.storage.postgres import APP_ROLE, PostgresStore, close_pools

URL = os.environ.get("CREDITMIND_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="CREDITMIND_TEST_DATABASE_URL is not set")
KEY = "test-backup-key-" + "0" * 32


@pytest.fixture
def empty_database():
    """A new database of its own, dropped afterwards."""
    names = []

    def create() -> str:
        name = f"creditmind_ops_{uuid4().hex[:8]}"
        with psycopg.connect(URL, autocommit=True) as server:
            server.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        names.append(name)
        return make_conninfo(URL, dbname=name)

    yield create
    close_pools()
    with psycopg.connect(URL, autocommit=True) as server:
        for name in names:
            server.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def test_the_login_check_passes_the_api_role_and_flags_the_owner(tmp_path):
    PostgresStore(URL).create_tables()
    password = "integration-test-only"
    PostgresStore(URL).create_app_role(password)
    assert login_problems(make_conninfo(URL, user=APP_ROLE, password=password)) == []
    owner = login_problems(URL)
    assert "The login can change the tables." in owner and "not using the restricted login" in owner[0]

    env = tmp_path / ".env"
    env.write_text("A=1\nCREDITMIND_DATABASE_URL=old\n", encoding="utf-8")
    set_env_value(env, "CREDITMIND_DATABASE_URL", "new")
    assert env.read_text(encoding="utf-8") == "A=1\nCREDITMIND_DATABASE_URL=new\n"


def test_api_requests_really_run_as_the_restricted_login():
    """Guards the guard in conftest.py: without it every API test would run as the owner."""
    store = PostgresStore(URL)
    app = FastAPI()

    @app.get("/who")
    def who():
        return store._run(lambda c: c.execute("SELECT current_user AS name").fetchone())

    add_request_logging(app)
    assert TestClient(app).get("/who").json() == {"name": APP_ROLE}
    assert store._run(lambda c: c.execute("SELECT current_user AS name").fetchone())["name"] != APP_ROLE


def test_a_new_database_is_migrated_once(empty_database):
    store = PostgresStore(empty_database())
    assert store.create_tables() == [m.version for m in migrate.load()]
    assert store.create_tables() == []
    assert store.schema_is_current()
    assert health.database_problems(store.url) == []


def test_a_failing_migration_leaves_nothing_behind(empty_database, tmp_path):
    url = empty_database()
    (tmp_path / "0001_ok.sql").write_text("CREATE TABLE kept (id int);", encoding="utf-8")
    (tmp_path / "0002_bad.sql").write_text("CREATE TABLE half (id int); SELECT nonsense;", encoding="utf-8")
    with pytest.raises(psycopg.Error):
        migrate.migrate(url, tmp_path)
    with psycopg.connect(url) as connection:
        assert connection.execute("SELECT to_regclass('kept'), to_regclass('half')").fetchone() == ("kept", None)
        assert connection.execute("SELECT version FROM schema_migrations").fetchall() == [(1,)]


def test_a_backup_restores_with_its_data_and_guards(empty_database, tmp_path):
    url = empty_database()
    store = PostgresStore(url)
    store.create_tables()
    store.save_assessment("alice", {"SK_ID_CURR": 1}, {
        "model_version": "m", "policy_version": "p", "policy_sha256": "s", "status": "needs_review"})

    path = backup.create(url, tmp_path, KEY)
    assert b"alice" not in path.read_bytes()
    assert backup.verify(path, url, KEY)["rows"]["assessments"] == 1

    copy = empty_database()
    backup.restore(path, copy, KEY)
    with psycopg.connect(copy) as connection:
        assert connection.execute("SELECT created_by FROM assessments").fetchall() == [("alice",)]
        with pytest.raises(psycopg.errors.RaiseException, match="cannot be changed"):
            connection.execute("DELETE FROM assessments")

    with pytest.raises(RuntimeError, match="already has tables"):
        backup.restore(path, copy, KEY)
    with pytest.raises(crypto.BadBackup):
        backup.verify(path, url, "another-key-" + "1" * 32)
    assert list(tmp_path.glob("*.partial")) == []
