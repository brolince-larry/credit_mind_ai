"""The records the fraud rules read, and the reviews of what they found."""
from datetime import date

from creditmind.lending.fraud import find_flags
from creditmind.mpesa.service import status

MPESA_DAYS = 90

# the newest name and phone for each customer, and who first recorded them
DETAILS = """
SELECT DISTINCT ON (d.application_id) d.application_id, d.full_name, d.phone, d.recorded_by, d.created_at,
       (SELECT f.recorded_by FROM customer_details f WHERE f.application_id = d.application_id
        ORDER BY f.id LIMIT 1) AS registered_by
FROM customer_details d ORDER BY d.application_id, d.id DESC"""

IDENTITY = """
SELECT DISTINCT ON (application_id) application_id, number_hash, full_name, checked_by, created_at
FROM identity_checks ORDER BY application_id, id DESC"""

REVERSALS = """
SELECT p.id AS payment_id, p.reference, p.recorded_by, p.created_at AS recorded_at,
       r.recorded_by AS reversed_by, r.created_at AS reversed_at, r.reason, l.application_id
FROM payments r JOIN payments p ON p.id = r.reverses JOIN loans l ON l.id = p.loan_id"""


class FraudStore:
    """Mixed into PostgresStore."""

    def fraud_flags(self) -> list[dict]:
        """Every current flag with its latest review and the customers' names."""
        def work(c):
            return (c.execute(DETAILS).fetchall(), c.execute(IDENTITY).fetchall(),
                    c.execute(REVERSALS).fetchall(),
                    c.execute("SELECT * FROM refused_id_checks ORDER BY id").fetchall(),
                    c.execute("SELECT * FROM fraud_reviews ORDER BY id").fetchall(),
                    c.execute("SELECT id, application_id FROM loans").fetchall())

        details, identity, reversals, refused, reviews, numbers = self._run(work)
        by_loan = {row["id"]: row["application_id"] for row in numbers}
        problems = [r | {"application_id": by_loan[r["loan_id"]]}
                    for r in self.mpesa_requests_since(MPESA_DAYS) if status(r) == "needs_attention"]

        # worked out on each call; keep the results if the book grows large
        flags = find_flags(details=details, identity=identity, refused=refused, loans=self.list_loans(),
                           approvers=self.loan_approvers(), reversals=reversals, mpesa_problems=problems,
                           today=date.today())
        names = {row["application_id"]: row["full_name"] for row in details}
        latest = {row["flag_key"]: row for row in reviews}
        for flag in flags:
            flag["customers"] = [{"application_id": n, "full_name": names.get(n)} for n in flag["customers"]]
            review = latest.get(flag["key"])
            flag["review"] = review and {k: review[k] for k in ("verdict", "note", "reviewed_by", "created_at")}
        return flags

    def save_fraud_review(self, flag: dict, actor: str, verdict: str, note: str) -> None:
        numbers = [c["application_id"] for c in flag["customers"]]
        self._run(lambda c: c.execute(
            """INSERT INTO fraud_reviews (flag_key, application_ids, reviewed_by, verdict, note)
               VALUES (%s, %s, %s, %s, %s)""", (flag["key"], numbers, actor, verdict, note)))
