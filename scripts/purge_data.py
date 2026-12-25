"""Erase applicants' personal data (connects as the database owner).

    python scripts/purge_data.py --application 100002 --reason "erasure request 14"
    python scripts/purge_data.py --older-than-days 2555 --reason "retention period over"

Without --yes it only reports what it would erase. Erasing CANNOT BE UNDONE (backups
taken earlier still hold the data). What stays: the application ID, who decided what
and when, the model and policy versions, and the consent record.
Applicants who were given a loan are not erased: financial records must be kept.
"""
import argparse
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from creditmind.storage.postgres import PostgresStore, Refused


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--application", type=int)
    which.add_argument("--older-than-days", type=int)
    parser.add_argument("--reason", required=True)
    parser.add_argument("--yes", action="store_true", help="really erase")
    args = parser.parse_args()
    if args.older_than_days is not None and args.older_than_days < 1:
        raise SystemExit("--older-than-days must be at least 1.")

    url = os.environ.get("CREDITMIND_DATABASE_URL")
    if not url:
        raise SystemExit("Set CREDITMIND_DATABASE_URL first.")
    store = PostgresStore(url)
    found = [args.application] if args.application is not None else store.find_older_than(args.older_than_days)

    if not args.yes:
        print(f"Would erase {len(found)} application(s): {found[:20]}{' …' if len(found) > 20 else ''}")
        print("Nothing changed. Add --yes to erase.")
        return
    try:
        changed = sum(store.erase_application(application, args.reason) for application in found)
    except Refused as error:
        raise SystemExit(str(error))
    print(f"Erased personal data in {changed} assessment(s) of {len(found)} application(s).")


if __name__ == "__main__":
    main()
