"""Customers: a name and phone for each customer number, and everything filed under it."""
import re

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

    def save_customer(self, application_id: int, actor: str, full_name: str, phone: str) -> bool:
        """False if nobody with that number has been assessed."""
        return bool(self._run(lambda c: c.execute(
            """INSERT INTO customer_details (recorded_by, application_id, full_name, phone)
               SELECT %s, %s, %s, %s WHERE EXISTS (SELECT 1 FROM assessments WHERE application_id = %s)
               RETURNING 1""",
            (actor, application_id, full_name, phone, application_id)).fetchone()))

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
            return details, [row["id"] for row in ids]

        found = self._run(work)
        if found is None:
            return None
        details, loan_ids = found
        return {"application_id": application_id, "details": details,
                "assessments": self.list_assessments(200, application_id=application_id),
                "loans": [self.get_loan(loan_id) for loan_id in loan_ids],
                "identity": self.identity(application_id)}
