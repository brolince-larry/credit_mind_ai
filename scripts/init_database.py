"""Create the tables in the database named by CREDITMIND_DATABASE_URL (as its owner).

If CREDITMIND_APP_DB_PASSWORD is set, also create the restricted login for the API.
"""
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from creditmind.storage.postgres import APP_ROLE, PostgresStore


def main():
    url = os.environ.get("CREDITMIND_DATABASE_URL")
    if not url:
        raise SystemExit("Set CREDITMIND_DATABASE_URL first.")
    store = PostgresStore(url)
    applied = store.create_tables()
    print(f"Applied migrations: {', '.join(map(str, applied))}." if applied else "No new migrations.")
    print("Tables are ready.")
    password = os.environ.get("CREDITMIND_APP_DB_PASSWORD")
    if password:
        store.create_app_role(password)
        print(f"Restricted login '{APP_ROLE}' is ready.")


if __name__ == "__main__":
    main()
