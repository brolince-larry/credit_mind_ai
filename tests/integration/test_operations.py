"""Migrations and backup/restore against a real, disposable database."""
import os
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

from creditmind.ops import backup, crypto, health
from creditmind.storage import migrate
from creditmind.storage.postgres import PostgresStore, close_pools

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
