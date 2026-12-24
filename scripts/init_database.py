"""Create the audit tables in the database named by CREDITMIND_DATABASE_URL."""
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from creditmind.storage.postgres import PostgresStore


def main():
    url = os.environ.get("CREDITMIND_DATABASE_URL")
    if not url:
        raise SystemExit("Set CREDITMIND_DATABASE_URL first.")
    PostgresStore(url).create_tables()
    print("Audit tables are ready.")


if __name__ == "__main__":
    main()
