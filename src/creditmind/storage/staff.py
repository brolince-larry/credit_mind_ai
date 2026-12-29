"""What each member of staff has done, read from the records their actions left."""
from datetime import datetime

# the first time a customer's name and phone were recorded counts as registering them
REGISTERED = """SELECT DISTINCT ON (application_id) application_id, recorded_by AS actor, created_at AS at
                FROM customer_details ORDER BY application_id, id"""

# (who, when, what, customer number, detail) for everything a person can do
ACTIONS = f"""
    SELECT created_by AS actor, created_at AS at, 'assessed' AS action, application_id, NULL AS detail
      FROM assessments
    UNION ALL SELECT d.decided_by, d.created_at, 'decided', a.application_id, d.decision
      FROM decisions d JOIN assessments a ON a.id = d.assessment_id
    UNION ALL SELECT actor, at, 'registered_customer', application_id, NULL FROM ({REGISTERED}) r
    UNION ALL SELECT checked_by, created_at, 'checked_id', application_id, outcome FROM identity_checks
    UNION ALL SELECT created_by, created_at, 'made_offer', application_id, NULL FROM offers
    UNION ALL SELECT disbursed_by, created_at, 'opened_loan', application_id, NULL FROM loans
    UNION ALL SELECT p.recorded_by, p.created_at,
             CASE WHEN p.reverses IS NULL THEN 'recorded_payment' ELSE 'reversed_payment' END,
             l.application_id, p.reference
      FROM payments p JOIN loans l ON l.id = p.loan_id
    UNION ALL SELECT n.recorded_by, n.created_at, 'added_note', l.application_id, n.kind
      FROM loan_notes n JOIN loans l ON l.id = n.loan_id
    UNION ALL SELECT requested_by, created_at, 'asked_phone_change', application_id, NULL
      FROM phone_change_requests
    UNION ALL SELECT a.answered_by, a.created_at, 'answered_phone_change', r.application_id,
             CASE WHEN a.approved THEN 'approved' ELSE 'rejected' END
      FROM phone_change_answers a JOIN phone_change_requests r ON r.id = a.request_id
"""


class StaffStore:
    """Mixed into PostgresStore."""

    def staff_actions(self, since: datetime, username: str | None = None, limit: int | None = None) -> list[dict]:
        """Newest first. Without a name, everybody's."""
        who = "" if username is None else "AND actor = %(who)s"
        query = f"""SELECT * FROM ({ACTIONS}) actions WHERE at >= %(since)s {who}
                    ORDER BY at DESC LIMIT %(limit)s"""
        values = {"since": since, "who": username, "limit": limit}
        return self._run(lambda c: c.execute(query, values).fetchall())

    def loan_approvers(self) -> dict:
        """Assessment id -> who last approved it, for every assessment that became a loan."""
        rows = self._run(lambda c: c.execute(
            """SELECT DISTINCT ON (d.assessment_id) d.assessment_id, d.decided_by
               FROM decisions d JOIN offers o ON o.assessment_id = d.assessment_id
               JOIN loans l ON l.offer_id = o.id
               WHERE d.decision = 'approve' ORDER BY d.assessment_id, d.id DESC""").fetchall())
        return {row["assessment_id"]: row["decided_by"] for row in rows}

    def last_sign_ins(self) -> dict:
        rows = self._run(lambda c: c.execute(
            "SELECT username, max(created_at) AS at FROM auth_events WHERE event = 'signed_in' GROUP BY username"
        ).fetchall())
        return {row["username"]: row["at"] for row in rows}
