"""Things someone should be told about. Messages hold counts only, never names or numbers of people."""
import json
import shutil
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from creditmind.ops.backup import newest
from creditmind.storage.postgres import PostgresStore, StorageError

BACKUP_HOURS = 26  # a daily backup, with some slack
MIN_FREE_BYTES = 1024**3
FAILED_SIGN_INS = 20  # in an hour


def database_problems(url: str) -> list[str]:
    store = PostgresStore(url)
    try:
        if not store.schema_is_current():
            return ["The database needs migrating."]
        counts = store._run(lambda c: c.execute(
            """SELECT
                 (SELECT count(*) FROM users WHERE active AND locked_until > now()) AS locked,
                 (SELECT count(*) FROM auth_events WHERE event = 'sign_in_failed'
                    AND created_at > now() - interval '1 hour') AS failed,
                 (SELECT count(*) FROM mpesa_requests r WHERE r.created_at < now() - interval '1 hour'
                    AND NOT EXISTS (SELECT 1 FROM mpesa_events e
                                    WHERE e.checkout_request_id = r.checkout_request_id)) AS unconfirmed"""
        ).fetchone())
    except StorageError:
        return ["The database cannot be read."]
    problems = []
    if counts["locked"]:
        problems.append(f"Accounts locked after wrong passwords: {counts['locked']}.")
    if counts["failed"] >= FAILED_SIGN_INS:
        problems.append(f"Failed sign-ins in the last hour: {counts['failed']}.")
    if counts["unconfirmed"]:
        problems.append(f"M-PESA requests with no answer after an hour: {counts['unconfirmed']}.")
    return problems


def backup_problems(folder: Path, now: datetime | None = None,
                    min_free: int = MIN_FREE_BYTES) -> list[str]:
    latest = newest(folder) if folder.is_dir() else None
    if latest is None:
        return ["There is no backup."]
    problems = []
    age = (now or datetime.now(timezone.utc)).timestamp() - latest.stat().st_mtime
    if age > BACKUP_HOURS * 3600:
        problems.append(f"The newest backup is {int(age // 3600)} hours old.")
    if shutil.disk_usage(folder).free < min_free:
        problems.append("The backup disk is nearly full.")
    return problems


def send_alert(webhook: str, problems: list[str]) -> None:
    """POSTs {"text": ...}, which Slack, Teams-compatible relays and most alert tools accept."""
    if not webhook.startswith("https://"):
        raise ValueError("The alert address must start with https://")
    body = json.dumps({"text": "CreditMind needs attention:\n" + "\n".join(problems)}).encode()
    request = urllib.request.Request(webhook, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=10):
        pass
