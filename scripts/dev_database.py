"""A throwaway PostgreSQL for development: python scripts/dev_database.py start|stop

Lives in .devdb/ on port 55432, separate from any PostgreSQL already installed.
It has NO PASSWORD and listens on this computer only. Never put real applicant
data in it.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import psycopg

from creditmind.storage.postgres import PostgresStore

DATA = PROJECT_ROOT / ".devdb"
PORT = 55432
URL = f"postgresql://postgres@127.0.0.1:{PORT}/"
DATABASES = ("creditmind", "creditmind_test")


def tool(name: str) -> str:
    folder = os.environ.get("CREDITMIND_PG_BIN", r"C:\Program Files\PostgreSQL\17\bin")
    found = shutil.which(name, path=folder) or shutil.which(name)
    if not found:
        raise SystemExit(f"{name} not found. Set CREDITMIND_PG_BIN to PostgreSQL's bin folder.")
    return found


def run(*command, check=True) -> int:
    # own process group, so Ctrl+C in this terminal does not stop the database
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(command, check=check, creationflags=flags,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode


def running() -> bool:
    return DATA.exists() and run(tool("pg_ctl"), "status", "-D", str(DATA), check=False) == 0


def start():
    if not (DATA / "PG_VERSION").is_file():
        run(tool("initdb"), "-D", str(DATA), "-U", "postgres", "-A", "trust", "-E", "UTF8")
    if not running():
        run(tool("pg_ctl"), "start", "-w", "-D", str(DATA), "-l", str(DATA / "server.log"),
            "-o", f"-p {PORT} -h 127.0.0.1")
    with psycopg.connect(URL + "postgres", autocommit=True) as connection:
        existing = {row[0] for row in connection.execute("SELECT datname FROM pg_database")}
        for name in DATABASES:
            if name not in existing:
                connection.execute(f"CREATE DATABASE {name}")
    PostgresStore(URL + "creditmind").create_tables()
    print("Development database is running. In PowerShell:\n")
    print(f'$env:CREDITMIND_DATABASE_URL = "{URL}creditmind"')
    print(f'$env:CREDITMIND_TEST_DATABASE_URL = "{URL}creditmind_test"')


def stop():
    if running():
        run(tool("pg_ctl"), "stop", "-D", str(DATA), "-m", "fast")
    print("Development database is stopped.")


if __name__ == "__main__":
    actions = {"start": start, "stop": stop}
    if len(sys.argv) != 2 or sys.argv[1] not in actions:
        raise SystemExit(__doc__)
    actions[sys.argv[1]]()
