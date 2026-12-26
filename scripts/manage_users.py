"""Manage dashboard accounts (connects as the database owner, via CREDITMIND_DATABASE_URL).

    python scripts/manage_users.py add NAME [--role officer|finance|collections|auditor|admin]
    python scripts/manage_users.py set-role NAME --role ROLE
    python scripts/manage_users.py reset-password NAME
    python scripts/manage_users.py disable NAME | enable NAME | list
    python scripts/manage_users.py reset-two-step NAME     for a lost phone

enable also unlocks an account locked by failed sign-ins. Nothing shows while you
type a password. Automation may set CREDITMIND_NEW_PASSWORD instead.
"""
import argparse
import getpass
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from creditmind.auth.passwords import hash_password
from creditmind.auth.service import OFFICER, ROLES
from creditmind.storage.postgres import PostgresStore


def new_password_hash() -> str:
    password = os.environ.get("CREDITMIND_NEW_PASSWORD")
    if not password:
        password = getpass.getpass("New password (12+ characters): ")
        if getpass.getpass("Again: ") != password:
            raise SystemExit("The two passwords differ.")
    try:
        return hash_password(password)
    except ValueError as error:
        raise SystemExit(str(error))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=["add", "set-role", "reset-password", "reset-two-step", "disable", "enable", "list"])
    parser.add_argument("name", nargs="?")
    parser.add_argument("--role", choices=ROLES)
    args = parser.parse_args()

    url = os.environ.get("CREDITMIND_DATABASE_URL")
    if not url:
        raise SystemExit("Set CREDITMIND_DATABASE_URL first.")
    store = PostgresStore(url)

    if args.action == "list":
        for user in store.list_users():
            state = "disabled" if not user["active"] else "locked" if user["locked"] else "active"
            two_step = "two-step" if user["totp_enabled"] else ""
            print(f"{user['username']:<20} {user['role']:<12} {state:<9} {two_step}")
        return
    name = (args.name or "").strip().lower()
    if not name:
        raise SystemExit("Give the account name.")

    if args.action == "add":
        if not store.add_user(name, new_password_hash(), args.role or OFFICER):
            raise SystemExit(f"'{name}' already exists.")
    elif args.action == "set-role":
        if not args.role:
            raise SystemExit("Give --role.")
        if not store.change_user(name, role=args.role):
            raise SystemExit(f"No account '{name}'.")
    elif args.action == "reset-two-step":
        if not store.reset_two_step(name):
            raise SystemExit(f"No account '{name}'.")
    else:
        change = ({"password_hash": new_password_hash()} if args.action == "reset-password"
                  else {"active": args.action == "enable"})
        if not store.change_user(name, **change):
            raise SystemExit(f"No account '{name}'.")
    print(f"Done: {args.action} {name}")


if __name__ == "__main__":
    main()
