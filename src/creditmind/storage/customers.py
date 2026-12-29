"""Customers: a name and phone for each customer number, and everything filed under it."""
import re

from creditmind.storage.errors import Refused

# requests nobody has answered; a newer request for the same customer replaces an older one
PENDING = """
SELECT * FROM (
    SELECT DISTINCT ON (application_id) id, created_at, application_id, requested_by, full_name, old_phone, phone
    FROM phone_change_requests ORDER BY application_id, id DESC) r
WHERE NOT EXISTS (SELECT 1 FROM phone_change_answers a WHERE a.request_id = r.id)"""

SAVE_DETAILS = """INSERT INTO customer_details (recorded_by, application_id, full_name, phone)
                  VALUES (%s, %s, %s, %s)"""

# a person exists once they have been assessed
SEARCH = """
WITH details AS (
    SELECT DISTINCT ON (application_id) application_id, full_name, phone
    FROM customer_details ORDER BY application_id, id DESC),
people AS (
    SELECT application_id, max(created_at) AS last_assessed, count(*) AS assessments
    FROM assessments GROUP BY application_id)
SELECT p.application_id, p.last_assessed, p.assessments, d.full_name, d.phone,
       (SELECT count(*) FROM loans l WHERE l.application_id = p.application_id) AS loans
FROM people p LEFT JOIN details d USING (application_id)
WHERE {where}
ORDER BY p.last_assessed DESC LIMIT %(limit)s"""


class CustomerStore:
    """Mixed into PostgresStore, which provides _run."""

    def search_customers(self, text: str, limit: int = 25) -> list[dict]:
        """By customer number, phone or part of a name; everyone, newest first, when empty."""
        values = {"limit": limit}
        compact = re.sub(r"[\s+-]", "", text)
        if not text:
            where = "true"
        elif compact.isascii() and compact.isdigit():
            # a phone is stored as 2547..., and typed as 07...
            phone = "254" + compact[1:] if compact.startswith("0") else compact
            values |= {"number": int(compact) if len(compact) <= 18 else -1, "phone": f"%{phone}%"}
            where = "p.application_id = %(number)s OR (length(%(phone)s) >= 8 AND d.phone LIKE %(phone)s)"
        else:
            values["name"] = "%" + re.sub(r"([\\%_])", r"\\\1", text) + "%"
            where = "d.full_name ILIKE %(name)s"
        return self._run(lambda c: c.execute(SEARCH.format(where=where), values).fetchall())

    def save_customer(self, application_id: int, actor: str, full_name: str, phone: str) -> str | None:
        """'saved', or 'pending' when a second person has to approve the phone.

        None if nobody with that number has been assessed.
        """
        def work(c):
            c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"details:{application_id}",))
            if not c.execute("SELECT 1 FROM assessments WHERE application_id = %s", (application_id,)).fetchone():
                return None
            current = c.execute("SELECT phone FROM customer_details WHERE application_id = %s ORDER BY id DESC LIMIT 1",
                                (application_id,)).fetchone()
            # a phone opens the customer's loans in their app: changing it, or adding one to loans that
            # already exist, needs someone else
            guarded = (current["phone"] != phone if current else
                       c.execute("SELECT 1 FROM loans WHERE application_id = %s", (application_id,)).fetchone())
            if guarded:
                c.execute("""INSERT INTO phone_change_requests
                                 (application_id, requested_by, full_name, old_phone, phone)
                             VALUES (%s, %s, %s, %s, %s)""",
                          (application_id, actor, full_name, current and current["phone"], phone))
                return "pending"
            c.execute(SAVE_DETAILS, (actor, application_id, full_name, phone))
            return "saved"

        return self._run(work)

    def pending_phone_changes(self) -> list[dict]:
        return self._run(lambda c: c.execute(PENDING + " ORDER BY created_at").fetchall())

    def answer_phone_change(self, request_id: int, actor: str, approve: bool) -> bool:
        """False if there is no such waiting request."""
        def work(c):
            found = c.execute("SELECT application_id FROM phone_change_requests WHERE id = %s",
                              (request_id,)).fetchone()
            if not found:
                return False
            c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                      (f"details:{found['application_id']}",))
            request = c.execute(f"SELECT * FROM ({PENDING}) p WHERE id = %s", (request_id,)).fetchone()
            if not request:
                return False
            if approve and actor == request["requested_by"]:
                raise Refused("Someone else must approve a phone change you asked for.")
            c.execute("INSERT INTO phone_change_answers (request_id, answered_by, approved) VALUES (%s, %s, %s)",
                      (request_id, actor, approve))
            if approve:
                c.execute(SAVE_DETAILS, (request["requested_by"], request["application_id"],
                                         request["full_name"], request["phone"]))
            return True

        return self._run(work)

    def customer_name(self, application_id: int) -> str | None:
        row = self._run(lambda c: c.execute(
            "SELECT full_name FROM customer_details WHERE application_id = %s ORDER BY id DESC LIMIT 1",
            (application_id,)).fetchone())
        return row and row["full_name"]

    def get_customer(self, application_id: int) -> dict | None:
        def work(c):
            if not c.execute("SELECT 1 FROM assessments WHERE application_id = %s", (application_id,)).fetchone():
                return None
            details = c.execute(
                """SELECT full_name, phone, recorded_by, created_at FROM customer_details
                   WHERE application_id = %s ORDER BY id DESC LIMIT 1""", (application_id,)).fetchone()
            ids = c.execute("SELECT id FROM loans WHERE application_id = %s ORDER BY created_at DESC",
                            (application_id,)).fetchall()
            waiting = c.execute(f"SELECT * FROM ({PENDING}) p WHERE application_id = %s",
                                (application_id,)).fetchone()
            return details, [row["id"] for row in ids], waiting

        found = self._run(work)
        if found is None:
            return None
        details, loan_ids, waiting = found
        return {"application_id": application_id, "details": details, "phone_change": waiting,
                "assessments": self.list_assessments(200, application_id=application_id),
                "loans": [self.get_loan(loan_id) for loan_id in loan_ids],
                "identity": self.identity(application_id)}
