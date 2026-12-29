"""Migrations, encrypted files, request logs and backup checks. No database needed."""
import io
import json
import logging
import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from creditmind.ops import backup, crypto, health, logs
from creditmind.storage import migrate

KEY = "k" * 32


def seal(chunks, key=KEY) -> bytes:
    out = io.BytesIO()
    crypto.encrypt(chunks, out, key)
    return out.getvalue()


def open_up(data: bytes, key=KEY) -> list[bytes]:
    return list(crypto.decrypt(io.BytesIO(data), key))


def test_encrypted_chunks_come_back_and_are_not_readable():
    sealed = seal([b"first secret", b"second secret"])
    assert open_up(sealed) == [b"first secret", b"second secret"]
    assert b"secret" not in sealed


@pytest.mark.parametrize("damage", [
    lambda data: data[:-1],                                   # last byte lost
    lambda data: data[:len(crypto.MAGIC) + 16 + 4 + 3 + 16],  # whole second chunk lost
    lambda data: data[:-20] + bytes([data[-20] ^ 1]) + data[-19:],  # one bit changed
    lambda data: data + data[-23:],                           # something added
    lambda data: b"not a backup",
])
def test_a_damaged_file_is_refused(damage):
    with pytest.raises(crypto.BadBackup):
        open_up(damage(seal([b"one", b"two"])))


def test_the_wrong_or_a_short_key_is_refused():
    with pytest.raises(crypto.BadBackup, match="Wrong backup key"):
        open_up(seal([b"x"]), "z" * 32)
    with pytest.raises(ValueError, match="at least 32"):
        seal([b"x"], "short")


def write(folder, name, sql="SELECT 1;"):
    (folder / name).write_text(sql, encoding="utf-8")


def test_migrations_run_in_order_and_only_once(tmp_path):
    write(tmp_path, "0001_first.sql")
    write(tmp_path, "0002_second.sql", "SELECT 2;")
    first, second = migrate.load(tmp_path)
    assert migrate.pending({}, [first, second]) == [first, second]
    assert migrate.pending({1: first.sha256}, [first, second]) == [second]


def test_an_edited_or_unknown_migration_stops_the_run(tmp_path):
    write(tmp_path, "0001_first.sql")
    migrations = migrate.load(tmp_path)
    with pytest.raises(migrate.MigrationError, match="edited"):
        migrate.pending({1: "something else"}, migrations)
    with pytest.raises(migrate.MigrationError, match="does not"):
        migrate.pending({2: "x"}, migrations)


def test_line_endings_do_not_change_a_checksum():
    assert migrate.Migration(1, "a", "x;\r\ny;").sha256 == migrate.Migration(1, "a", "x;\ny;").sha256


@pytest.mark.parametrize("names", [["0002_late.sql"], ["0001_a.sql", "0001_b.sql"], ["first.sql"]])
def test_badly_numbered_migrations_are_refused(tmp_path, names):
    for name in names:
        write(tmp_path, name)
    with pytest.raises(migrate.MigrationError):
        migrate.load(tmp_path)


def test_the_shipped_migrations_load():
    assert migrate.load()[0].name == "baseline"


@pytest.fixture
def logged():
    app = FastAPI()

    @app.get("/v1/things/{thing}")
    def thing(thing: str):
        return {}

    @app.get("/health")
    def healthy():
        return {}

    @app.get("/broken")
    def broken():
        raise RuntimeError("applicant 0712345678")

    logs.add_request_logging(app)
    lines = io.StringIO()
    handler = logging.StreamHandler(lines)
    handler.setFormatter(logs.JsonLines())
    level = logs.log.level
    logs.log.addHandler(handler)
    logs.log.setLevel(logging.INFO)
    yield TestClient(app), lambda: [json.loads(line) for line in lines.getvalue().splitlines()]
    logs.log.removeHandler(handler)
    logs.log.setLevel(level)


def test_a_request_is_logged_by_route_not_by_address(logged):
    client, lines = logged
    response = client.get("/v1/things/private-42?phone=0712345678")
    [line] = lines()
    assert line["route"] == "/v1/things/{thing}"
    assert (line["method"], line["status"]) == ("GET", 200)
    assert line["request_id"] == response.headers["X-Request-ID"]
    assert "private-42" not in json.dumps(line) and "0712345678" not in json.dumps(line)


def test_health_checks_are_not_logged(logged):
    client, lines = logged
    client.get("/health")
    assert lines() == []


def test_a_proxy_request_id_is_kept_only_if_safe(logged):
    client, _ = logged
    assert client.get("/health", headers={"X-Request-ID": "abcd1234-ef"}).headers["X-Request-ID"] == "abcd1234-ef"
    assert client.get("/health", headers={"X-Request-ID": 'a"} fake'}).headers["X-Request-ID"] != 'a"} fake'


def test_a_crash_gives_a_reference_and_logs_no_message(logged):
    client, lines = logged
    response = client.get("/broken")
    assert response.status_code == 500
    assert response.headers["X-Request-ID"] in response.json()["detail"]
    error, request = lines()
    assert error["error"] == "RuntimeError" and "test_ops.py" in error["where"]
    assert request["status"] == 500
    assert "0712345678" not in json.dumps([error, request, response.json()])


def backup_file(folder, stamp):
    path = folder / f"creditmind-{stamp}{backup.SUFFIX}"
    path.write_bytes(b"x")
    return path


def test_old_backups_are_deleted_newest_kept(tmp_path):
    files = [backup_file(tmp_path, f"2026010{day}T000000Z") for day in (1, 2, 3)]
    assert backup.newest(tmp_path) == files[2]
    assert backup.prune(tmp_path, 2) == files[:1]
    with pytest.raises(ValueError):
        backup.prune(tmp_path, 0)


def test_missing_and_stale_backups_are_reported(tmp_path):
    assert health.backup_problems(tmp_path) == ["There is no backup."]
    path = backup_file(tmp_path, "20260101T000000Z")
    assert health.backup_problems(tmp_path, min_free=0) == []
    os.utime(path, (0, 0))
    assert "hours old" in health.backup_problems(tmp_path, min_free=0)[0]


def test_alerts_only_go_to_https():
    with pytest.raises(ValueError):
        health.send_alert("http://example.com", ["x"])


def test_the_password_is_passed_in_the_environment():
    env = backup.client_env("postgresql://me:pw@db:5432/lending")
    assert (env["PGHOST"], env["PGUSER"], env["PGPASSWORD"], env["PGDATABASE"]) == ("db", "me", "pw", "lending")
