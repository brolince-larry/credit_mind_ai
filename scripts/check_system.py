"""Is anything wrong? Run it every few minutes, for example from Windows Task Scheduler.

Prints each problem and exits with code 1 if there are any. Uses CREDITMIND_DATABASE_URL,
CREDITMIND_BACKUP_DIR (default: backups/) and, if set, sends to CREDITMIND_ALERT_WEBHOOK.
"""
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from creditmind.ops import health


def main() -> int:
    url = os.environ.get("CREDITMIND_DATABASE_URL")
    if not url:
        raise SystemExit("Set CREDITMIND_DATABASE_URL first.")
    folder = Path(os.environ.get("CREDITMIND_BACKUP_DIR") or PROJECT_ROOT / "backups")
    problems = health.database_problems(url) + health.backup_problems(folder)
    for problem in problems:
        print(f"ALERT: {problem}")
    if not problems:
        print("Everything checked is fine.")
    elif webhook := os.environ.get("CREDITMIND_ALERT_WEBHOOK"):
        health.send_alert(webhook, problems)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
