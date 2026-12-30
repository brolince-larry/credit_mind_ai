"""Warning signs worth a person's look. None of them proves fraud, and nothing is decided here.

Each rule reads records the system already keeps. No database here, so the rules are testable.
"""
import hashlib
from datetime import date, timedelta

NEVER_PAID_DAYS = 30
QUICK = timedelta(hours=24)
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def _key(rule: str, subject) -> str:
    """Stable for the same records, and holds nothing personal. A new record in the group reopens it."""
    text = ",".join(sorted(str(part) for part in subject))
    return f"{rule}-{hashlib.sha256(text.encode()).hexdigest()[:20]}"


def _flag(rule, severity, title, explanation, subject, customers, staff, at) -> dict:
    return {"key": _key(rule, subject), "rule": rule, "severity": severity, "title": title,
            "explanation": explanation, "customers": sorted(set(customers)),
            "staff": sorted({name for name in staff if name}), "at": at}


def _groups(rows: list[dict], by: str) -> list[list[dict]]:
    found: dict = {}
    for row in rows:
        if row[by]:
            found.setdefault(row[by], []).append(row)
    return [group for group in found.values() if len(group) > 1]


def _different_names(group: list[dict]) -> bool:
    return len({" ".join(row["full_name"].lower().split()) for row in group}) > 1


def find_flags(*, details, identity, refused, loans, approvers, reversals, mpesa_problems, today: date) -> list[dict]:
    """`details` and `identity` hold the newest record for each customer number."""
    flags = []
    registered_by = {row["application_id"]: row["registered_by"] for row in details}

    # verifying a second customer with the same ID is refused, so what there is to see is the attempt
    attempts: dict = {}
    for row in refused:
        attempts.setdefault((row["application_id"], row["other_application_id"]), []).append(row)
    for numbers, rows in attempts.items():
        flags.append(_flag(
            "shared_id", "high", "An ID number already used by another customer",
            f"Entered for customer {numbers[0]}, but it is verified for customer {numbers[1]}. "
            f"Refused {len(rows)} time(s). Check the document itself: it may be a typing mistake.",
            numbers, numbers, [row["checked_by"] for row in rows], max(row["created_at"] for row in rows)))

    for group in _groups(details, "phone"):
        if _different_names(group):
            numbers = [row["application_id"] for row in group]
            flags.append(_flag(
                "shared_phone", "medium", "One phone number under different names",
                "Whoever holds this phone receives codes and payment prompts for all of these customers.",
                numbers, numbers, [row["recorded_by"] for row in group], max(row["created_at"] for row in group)))

    checked_by = {row["application_id"]: row["checked_by"] for row in identity}
    for loan in loans:
        number = loan["application_id"]
        approver = approvers.get(loan["assessment_id"])
        if approver and registered_by.get(number) == approver == checked_by.get(number):
            flags.append(_flag(
                "one_person", "low", "One person handled the whole file",
                f"{approver} registered the customer, checked the ID and approved the loan. "
                "Common in a small team; worth a spot check that the customer exists.",
                [loan["id"]], [number], [approver], loan["created_at"]))

        first_due = date.fromisoformat(loan["schedule"][0]["due"])
        if loan["paid"] == 0 and (today - first_due).days >= NEVER_PAID_DAYS:
            flags.append(_flag(
                "never_paid", "high", "Nothing ever paid",
                f"The first instalment was due {(today - first_due).days} days ago and no money has arrived.",
                [loan["id"]], [number], [approver, loan["disbursed_by"]], loan["created_at"]))

    for row in reversals:
        if row["reversed_at"] - row["recorded_at"] <= QUICK:
            flags.append(_flag(
                "quick_reversal", "medium", "Payment reversed within a day",
                f"Payment {row['reference']} was recorded and then reversed. Reason given: {row['reason']}",
                [row["payment_id"]], [row["application_id"]], [row["recorded_by"], row["reversed_by"]],
                row["reversed_at"]))

    for row in mpesa_problems:
        flags.append(_flag(
            "mpesa_mismatch", "medium", "M-PESA payment that does not match the books",
            "M-PESA's answers about a payment request do not agree. Check the M-PESA statement.",
            [row["checkout_request_id"]], [row["application_id"]], [row["requested_by"]], row["created_at"]))

    return sorted(flags, key=lambda f: (SEVERITY_ORDER[f["severity"]], -f["at"].timestamp()))
