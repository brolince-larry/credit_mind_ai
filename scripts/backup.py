"""Encrypted database backups.

  python scripts/backup.py create            back up now, then prove it restores
  python scripts/backup.py verify [FILE]     restore into a temporary database and compare
  python scripts/backup.py restore FILE      into CREDITMIND_RESTORE_URL, a new empty database
  python scripts/backup.py schedule          create every 24 hours, keeping the newest 14

Needs CREDITMIND_DATABASE_URL (as the owner) and CREDITMIND_BACKUP_KEY (32+ characters).
Keep a copy of the key somewhere else: without it no backup can be read.
"""
import argparse
import os
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from creditmind.ops import backup, health


def setting(name: str) -> str:
    value = os.environ.get(name)
    env = PROJECT_ROOT / ".env"
    if not value and env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            key, _, found = line.partition("=")
            if key.strip() == name:
                value = found.strip()
    if not value:
        raise SystemExit(f"Set {name} first.")
    return value


def make_one(url: str, folder: Path, key: str, keep: int) -> None:
    path = backup.create(url, folder, key)
    manifest = backup.verify(path, url, key)
    print(f"Backed up and test-restored {sum(manifest['rows'].values())} rows: {path}", flush=True)
    # only after the new one is known to be good
    for old in backup.prune(folder, keep):
        print(f"Deleted old backup {old.name}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["create", "verify", "restore", "schedule"])
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--keep", type=int, default=14)
    parser.add_argument("--every-hours", type=float, default=24)
    args = parser.parse_args()
    folder = Path(os.environ.get("CREDITMIND_BACKUP_DIR") or PROJECT_ROOT / "backups")
    key = setting("CREDITMIND_BACKUP_KEY")

    try:
        if args.action == "restore":
            if not args.file:
                raise SystemExit("Name the backup file to restore.")
            manifest = backup.restore(args.file, setting("CREDITMIND_RESTORE_URL"), key)
            print(f"Restored the backup of {manifest['created_at']}. "
                  "Now run init_database.py on it to set the permissions.")
            return
        # not from .env: that holds the API's restricted login, and a backup needs the owner's
        url = os.environ.get("CREDITMIND_DATABASE_URL")
        if not url:
            raise SystemExit("Set CREDITMIND_DATABASE_URL to the database owner's address first.")
        if args.action == "create":
            make_one(url, folder, key, args.keep)
        elif args.action == "verify":
            path = args.file or backup.newest(folder)
            if not path:
                raise SystemExit("There is no backup to verify.")
            manifest = backup.verify(path, url, key)
            print(f"{path.name} restores correctly: {sum(manifest['rows'].values())} rows.")
        else:
            while True:
                try:
                    make_one(url, folder, key, args.keep)
                    problems = []
                except Exception as error:  # keep trying tomorrow, and say so now
                    print(f"BACKUP FAILED: {error}", flush=True)
                    problems = ["The backup failed."]
                problems += health.database_problems(url) + health.backup_problems(folder)
                for problem in problems:
                    print(f"ALERT: {problem}", flush=True)
                if problems and (webhook := os.environ.get("CREDITMIND_ALERT_WEBHOOK")):
                    try:
                        health.send_alert(webhook, problems)
                    except (OSError, ValueError) as error:
                        print(f"Could not send the alert: {type(error).__name__}", flush=True)
                time.sleep(args.every_hours * 3600)
    except (RuntimeError, ValueError, OSError) as error:
        raise SystemExit(str(error))


if __name__ == "__main__":
    main()
