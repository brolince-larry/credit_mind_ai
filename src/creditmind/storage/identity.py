"""Records of identity checks made by staff, and of phones confirmed by one-time code.

The ID number itself is never stored: only a keyed hash, to spot one ID used twice, and its last four
characters, so staff can tell which document was seen. No images are kept.
"""
from creditmind.storage.errors import Refused

LATEST = "SELECT * FROM identity_checks WHERE application_id = %s ORDER BY id DESC LIMIT 1"
# a check counts only while the recorded name is the one that was checked
STILL_NAMED = """SELECT 1 FROM customer_details d WHERE d.application_id = %s
                 AND d.id = (SELECT max(id) FROM customer_details WHERE application_id = d.application_id)
                 AND lower(regexp_replace(d.full_name, '\\s+', ' ', 'g'))
                     = lower(regexp_replace(%s, '\\s+', ' ', 'g'))"""


def _status(c, application_id: int) -> str:
    check = c.execute(LATEST, (application_id,)).fetchone()
    if not check:
        return "not_checked"
    if check["outcome"] == "rejected":
        return "rejected"
    named = c.execute(STILL_NAMED, (application_id, check["full_name"])).fetchone()
    return "verified" if named else "name_changed"


class IdentityStore:
    """Mixed into PostgresStore, which provides _run."""

    def save_identity_check(self, application_id: int, actor: str, outcome: str, document: str,
                            number_hash: str, last4: str, note: str) -> bool:
        """False if the customer has no recorded name to check against."""
        def work(c):
            c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"identity:{number_hash}",))
            details = c.execute(
                "SELECT full_name FROM customer_details WHERE application_id = %s ORDER BY id DESC LIMIT 1",
                (application_id,)).fetchone()
            if not details:
                return False
            if outcome == "verified":
                other = c.execute(
                    """SELECT application_id FROM (
                           SELECT DISTINCT ON (application_id) application_id, number_hash, outcome
                           FROM identity_checks ORDER BY application_id, id DESC) latest
                       WHERE number_hash = %s AND outcome = 'verified' AND application_id <> %s""",
                    (number_hash, application_id)).fetchone()
                if other:  # keep the attempt: it is worth someone's look
                    c.execute("""INSERT INTO refused_id_checks (checked_by, application_id, other_application_id)
                                 VALUES (%s, %s, %s)""", (actor, application_id, other["application_id"]))
                    return other["application_id"]
            c.execute("""INSERT INTO identity_checks (application_id, checked_by, outcome, document, number_hash,
                             number_last4, full_name, note) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                      (application_id, actor, outcome, document, number_hash, last4, details["full_name"], note))
            return True

        result = self._run(work)
        if type(result) is not bool:  # raised after the transaction, so the attempt is kept
            raise Refused(f"That ID is already verified for customer {result}.")
        return result

    def identity_status(self, application_id: int) -> str:
        return self._run(lambda c: _status(c, application_id))

    def identity(self, application_id: int) -> dict:
        def work(c):
            check = c.execute(
                """SELECT created_at, checked_by, outcome, document, number_last4, note FROM identity_checks
                   WHERE application_id = %s ORDER BY id DESC LIMIT 1""", (application_id,)).fetchone()
            phone = c.execute(
                """SELECT p.confirmed_at, p.simulated FROM phone_confirmations p
                   WHERE p.phone = (SELECT phone FROM customer_details WHERE application_id = %s
                                    ORDER BY id DESC LIMIT 1)""", (application_id,)).fetchone()
            return {"status": _status(c, application_id), "check": check, "phone_confirmed": phone}

        return self._run(work)

    def confirm_phone(self, phone: str, simulated: bool) -> None:
        self._run(lambda c: c.execute(
            "INSERT INTO phone_confirmations (phone, simulated) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (phone, simulated)))
