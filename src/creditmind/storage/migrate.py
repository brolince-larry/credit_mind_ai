"""Numbered database migrations, applied once each and recorded.

Add a change as migrations/NNNN_short_name.sql. Never edit a file that has been applied
anywhere: its checksum is stored, and a changed file stops the run.
"""
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import psycopg

FOLDER = Path(__file__).with_name("migrations")
FILE_NAME = re.compile(r"(\d{4})_([a-z0-9_]+)\.sql")
LOCK = 4_209_113  # any fixed number: only one process migrates a database at a time

HISTORY = """CREATE TABLE IF NOT EXISTS schema_migrations (
    version    int         PRIMARY KEY,
    name       text        NOT NULL,
    sha256     text        NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT now())"""


class MigrationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    sql: str

    @property
    def sha256(self) -> str:
        # line endings differ between Windows and Linux checkouts of the same file
        return hashlib.sha256(self.sql.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def load(folder: Path = FOLDER) -> list[Migration]:
    """The migrations on disk, in order. Numbers must run 1, 2, 3 without gaps."""
    found = []
    for path in sorted(folder.glob("*.sql")):
        match = FILE_NAME.fullmatch(path.name)
        if not match:
            raise MigrationError(f"{path.name} must be named like 0002_add_column.sql")
        found.append(Migration(int(match[1]), match[2], path.read_text(encoding="utf-8")))
    if [m.version for m in found] != list(range(1, len(found) + 1)):
        raise MigrationError("Migration numbers must start at 0001 with no gaps or repeats.")
    return found


def pending(applied: dict[int, str], migrations: list[Migration]) -> list[Migration]:
    """What still has to run, given {version: checksum} from the database."""
    known = {m.version: m for m in migrations}
    for version, checksum in applied.items():
        if version not in known:
            raise MigrationError(f"The database has migration {version}, which this code does not. "
                                 "Update the code.")
        if known[version].sha256 != checksum:
            raise MigrationError(f"Migration {version} was edited after it was applied. "
                                 "Restore it and put the change in a new file.")
    return [m for m in migrations if m.version not in applied]


def migrate(url: str, folder: Path = FOLDER) -> list[int]:
    """Apply what is missing, as the database owner. Returns the versions applied."""
    migrations = load(folder)
    with psycopg.connect(url, autocommit=True, connect_timeout=5) as connection:
        # held until the connection closes, so two starting servers cannot both migrate
        connection.execute("SELECT pg_advisory_lock(%s)", (LOCK,))
        connection.execute(HISTORY)
        applied = dict(connection.execute("SELECT version, sha256 FROM schema_migrations").fetchall())
        done = []
        for migration in pending(applied, migrations):
            # all of one file or none of it
            with connection.transaction():
                connection.execute(migration.sql)
                connection.execute(
                    "INSERT INTO schema_migrations (version, name, sha256) VALUES (%s, %s, %s)",
                    (migration.version, migration.name, migration.sha256))
            done.append(migration.version)
        return done
