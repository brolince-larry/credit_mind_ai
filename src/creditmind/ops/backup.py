"""Encrypted PostgreSQL backups, and proof that they restore."""
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from creditmind.ops import crypto

SUFFIX = ".cmbk"
WINDOWS_PG = r"C:\Program Files\PostgreSQL\17\bin"


def tool(name: str) -> str:
    folder = os.environ.get("CREDITMIND_PG_BIN", WINDOWS_PG)
    found = shutil.which(name, path=folder) or shutil.which(name)
    if not found:
        raise RuntimeError(f"{name} not found. Set CREDITMIND_PG_BIN to PostgreSQL's bin folder.")
    return found


def client_env(url: str) -> dict:
    """The connection for pg_dump and pg_restore. In the environment, not on the command
    line, where other users of the computer could read the password."""
    parts = conninfo_to_dict(url)
    names = {"host": "PGHOST", "port": "PGPORT", "user": "PGUSER", "password": "PGPASSWORD",
             "dbname": "PGDATABASE", "sslmode": "PGSSLMODE"}
    return os.environ | {env: str(parts[key]) for key, env in names.items() if parts.get(key)}


def describe(connection) -> dict:
    """What a restored copy must match: rows per table, triggers, migrations."""
    tables = [row[0] for row in connection.execute(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename")]
    rows = {name: connection.execute(
        sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(name))).fetchone()[0]
        for name in tables}
    triggers = connection.execute("SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal").fetchone()[0]
    return {"rows": rows, "triggers": triggers}


def create(url: str, folder: Path, secret: str, now: datetime | None = None) -> Path:
    now = now or datetime.now(timezone.utc)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"creditmind-{now:%Y%m%dT%H%M%SZ}{SUFFIX}"
    partial = target.with_suffix(".partial")
    with psycopg.connect(url, connect_timeout=5) as connection:
        # the counts and the dump must see the same moment, even while people are working
        connection.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        snapshot = connection.execute("SELECT pg_export_snapshot()").fetchone()[0]
        manifest = describe(connection) | {"created_at": now.isoformat()}
        dump = subprocess.Popen([tool("pg_dump"), "-Fc", "--snapshot", snapshot],
                                env=client_env(url), stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        def chunks():
            yield json.dumps(manifest).encode()
            while block := dump.stdout.read(crypto.CHUNK):
                yield block

        try:
            with partial.open("wb") as out:
                crypto.encrypt(chunks(), out, secret)
            errors = dump.stderr.read().decode(errors="replace")
            if dump.wait() != 0:
                raise RuntimeError(f"pg_dump failed: {errors.strip()}")
            partial.replace(target)  # a half-written file never looks like a backup
        finally:
            dump.kill()
            dump.wait()
            dump.stdout.close()
            dump.stderr.close()
            partial.unlink(missing_ok=True)
    return target


def read_manifest(path: Path, secret: str) -> dict:
    """Checks the whole file, so nothing is restored from a damaged one."""
    with path.open("rb") as source:
        chunks = crypto.decrypt(source, secret)
        manifest = json.loads(next(chunks))
        for _ in chunks:
            pass
    return manifest


def restore(path: Path, url: str, secret: str) -> dict:
    """Into an empty database only. Returns the manifest."""
    manifest = read_manifest(path, secret)
    with psycopg.connect(url, connect_timeout=5) as connection:
        if connection.execute("SELECT 1 FROM pg_tables WHERE schemaname = 'public' LIMIT 1").fetchone():
            raise RuntimeError("That database already has tables. Restore into a new, empty one.")
    # logins differ between servers; init_database.py sets the permissions again afterwards
    load = subprocess.Popen(
        [tool("pg_restore"), "--no-owner", "--no-privileges", "--single-transaction", "--exit-on-error",
         "--dbname", conninfo_to_dict(url)["dbname"]],
        env=client_env(url), stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        with path.open("rb") as source:
            chunks = crypto.decrypt(source, secret)
            next(chunks)  # the manifest
            for chunk in chunks:
                load.stdin.write(chunk)
        _, errors = load.communicate()
        if load.returncode != 0:
            raise RuntimeError(f"pg_restore failed: {errors.decode(errors='replace').strip()}")
    finally:
        load.kill()
        load.wait()
    return manifest


def verify(path: Path, url: str, secret: str) -> dict:
    """Restore into a temporary database, compare, drop it. Needs a login that can create databases."""
    name = f"creditmind_verify_{uuid4().hex[:8]}"
    copy = make_conninfo(url, dbname=name)
    with psycopg.connect(url, autocommit=True, connect_timeout=5) as server:
        server.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            manifest = restore(path, copy, secret)
            with psycopg.connect(copy) as connection:
                restored = describe(connection)
        finally:
            server.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
    if restored != {"rows": manifest["rows"], "triggers": manifest["triggers"]}:
        different = sorted(table for table in manifest["rows"] | restored["rows"]
                           if manifest["rows"].get(table) != restored["rows"].get(table))
        raise RuntimeError(f"The restored copy differs: {', '.join(different) or 'triggers'}.")
    return manifest


def newest(folder: Path) -> Path | None:
    # the names hold the time, so they sort by age
    return max(folder.glob(f"creditmind-*{SUFFIX}"), default=None)


def prune(folder: Path, keep: int) -> list[Path]:
    """Delete all but the newest `keep` backups."""
    if keep < 1:
        raise ValueError("Keep at least one backup.")
    old = sorted(folder.glob(f"creditmind-*{SUFFIX}"))[:-keep]
    for path in old:
        path.unlink()
    return old
