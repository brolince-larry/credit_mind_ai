"""Set up CreditMind on your own PostgreSQL server, or check it again with --check.

  python scripts/setup_database.py

Asks for the server's postgres password (not stored), creates the database, applies the
migrations, creates the API's restricted login and writes its address to .env. Then it
offers to create staff accounts. Safe to run again: it gives the API login a new password.
"""
import argparse
import getpass
import os
import secrets
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from creditmind.auth.passwords import hash_password
from creditmind.auth.roles import ROLES
from creditmind.ops.database import login_problems, set_env_value
from creditmind.storage.postgres import APP_ROLE, PostgresStore

SETTING = "CREDITMIND_DATABASE_URL"


def saved_url(env_file: Path) -> str:
    for line in env_file.read_text(encoding="utf-8").splitlines() if env_file.is_file() else []:
        name, _, value = line.partition("=")
        if name.strip() == SETTING:
            return value.strip()
    raise SystemExit(f"{env_file} has no {SETTING}. Run this script without --check first.")


def check(url: str) -> None:
    problems = login_problems(url)
    for problem in problems:
        print(f"PROBLEM: {problem}")
    if problems:
        raise SystemExit(1)
    print("Checked: the API's login can use the database but cannot alter the audit trail or delete accounts.")


def add_accounts(store: PostgresStore) -> None:
    print(f"\nStaff accounts. Roles: {', '.join(ROLES)}. Press Enter on an empty name to finish.")
    while name := input("Account name: ").strip().lower():
        role = input("Role: ").strip().lower()
        if role not in ROLES:
            print("That is not a role.")
            continue
        password = getpass.getpass("Password (12+ characters, nothing shows): ")
        if getpass.getpass("Again: ") != password:
            print("The two differ.")
            continue
        try:
            added = store.add_user(name, hash_password(password), role)
        except ValueError as error:
            print(error)
            continue
        print(f"Created {name}." if added else f"'{name}' already exists; left as it was.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5432)
    parser.add_argument("--database", default="creditmind")
    parser.add_argument("--owner", default="postgres", help="a login that may create databases and roles")
    parser.add_argument("--env-file", type=Path, default=PROJECT_ROOT / ".env")
    parser.add_argument("--check", action="store_true", help="only check what .env points at")
    parser.add_argument("--no-accounts", action="store_true")
    args = parser.parse_args()

    if args.check:
        check(saved_url(args.env_file))
        return

    password = os.environ.get("PGPASSWORD")
    if password is None:
        password = getpass.getpass(f"Password for the PostgreSQL user '{args.owner}' (nothing shows): ")
    server = dict(host=args.host, port=args.port, user=args.owner, password=password, connect_timeout=5)
    try:
        with psycopg.connect(make_conninfo(dbname="postgres", **server), autocommit=True) as connection:
            if not connection.execute("SELECT 1 FROM pg_database WHERE datname = %s", (args.database,)).fetchone():
                connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(args.database)))
                print(f"Created database '{args.database}'.")
    except psycopg.OperationalError as error:
        raise SystemExit(f"Could not connect. Is the server running, and the password right?\n{error}")

    store = PostgresStore(make_conninfo(dbname=args.database, **server))
    applied = store.create_tables()
    print(f"Applied migrations: {', '.join(map(str, applied))}." if applied else "No new migrations.")
    app_password = secrets.token_hex(24)
    store.create_app_role(app_password)
    url = f"postgresql://{APP_ROLE}:{app_password}@{args.host}:{args.port}/{args.database}"
    set_env_value(args.env_file, SETTING, url)
    print(f"Saved the API's login to {args.env_file.name} as {SETTING}.")
    check(url)
    if not args.no_accounts:
        add_accounts(store)


if __name__ == "__main__":
    main()
