"""M-PESA requests and what M-PESA said about them. Both are only ever added to."""
from uuid import UUID

from creditmind.mpesa.service import status
from creditmind.storage.errors import Refused

PROMPT_WAIT_MINUTES = 2  # one phone prompt at a time per loan

REQUESTS = """
SELECT r.*,
       EXISTS (SELECT 1 FROM payments p WHERE p.loan_id = r.loan_id AND (
                   p.mpesa_checkout_id = r.checkout_request_id OR p.reference IN (
                       SELECT receipt FROM mpesa_events e
                       WHERE e.checkout_request_id = r.checkout_request_id AND receipt IS NOT NULL))) AS posted,
       (SELECT to_jsonb(e) FROM mpesa_events e WHERE e.checkout_request_id = r.checkout_request_id
          AND e.source = 'callback' ORDER BY (e.result_code = 0) DESC, e.id DESC LIMIT 1) AS callback,
       (SELECT e.result_code FROM mpesa_events e WHERE e.checkout_request_id = r.checkout_request_id
          AND e.source = 'query' ORDER BY e.id DESC LIMIT 1) AS query_code
FROM mpesa_requests r"""


class MpesaStore:
    """Mixed into PostgresStore, which provides _run."""

    def open_for_request(self, loan_id: UUID, amount: int) -> None:
        """Refuse before the customer's phone is prompted."""
        def work(c):
            loan = c.execute(
                """SELECT (SELECT sum((row ->> 'amount')::bigint) FROM jsonb_array_elements(l.schedule) row)
                              - coalesce((SELECT sum(amount) FROM payments p WHERE p.loan_id = l.id), 0) AS balance
                   FROM loans l WHERE l.id = %s""", (loan_id,)).fetchone()
            if not loan:
                return False
            if amount > loan["balance"]:
                raise Refused(f"That is more than the {loan['balance'] / 100:,.2f} still owed.")
            recent = c.execute(
                REQUESTS + " WHERE r.loan_id = %s AND r.created_at > now() - make_interval(mins => %s)",
                (loan_id, PROMPT_WAIT_MINUTES)).fetchall()
            if any(status(r) == "waiting" for r in recent):
                raise Refused("A request is already waiting on the customer's phone.")
            return True

        return self._run(work)

    def save_mpesa_request(self, loan_id: UUID, actor: str, phone: str, amount: int, merchant_id: str,
                           checkout_id: str) -> None:
        self._run(lambda c: c.execute(
            """INSERT INTO mpesa_requests (loan_id, requested_by, phone, amount, merchant_request_id,
                   checkout_request_id) VALUES (%s, %s, %s, %s, %s, %s)""",
            (loan_id, actor, phone, amount, merchant_id, checkout_id)))

    def mpesa_request(self, checkout_id: str) -> dict | None:
        return self._run(lambda c: c.execute(
            REQUESTS + " WHERE r.checkout_request_id = %s", (checkout_id,)).fetchone())

    def add_mpesa_event(self, checkout_id: str, source: str, result_code: int, result_desc: str = "",
                        receipt: str | None = None, amount: int | None = None) -> None:
        self._run(lambda c: c.execute(
            """INSERT INTO mpesa_events (checkout_request_id, source, result_code, result_desc, receipt, amount)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (checkout_id, source, result_code, result_desc, receipt, amount)))

    def mpesa_requests_since(self, days: int) -> list[dict]:
        return self._run(lambda c: c.execute(
            REQUESTS + " WHERE r.created_at >= now() - make_interval(days => %s) ORDER BY r.created_at DESC",
            (days,)).fetchall())

    def all_payments(self) -> list[dict]:
        return self._run(lambda c: c.execute(
            """SELECT p.reference, p.amount, p.recorded_by,
                      EXISTS (SELECT 1 FROM payments r WHERE r.reverses = p.id) AS reversed
               FROM payments p WHERE p.reverses IS NULL""").fetchall())
