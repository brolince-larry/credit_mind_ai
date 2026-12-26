"""Customer sign-in codes, sessions and offer acceptances."""
import hashlib
import secrets
from uuid import UUID

CODE_MINUTES = 5
CODE_TRIES = 5
SESSION_MINUTES = 30
MOST_CODES = ((15, 3), (24 * 60, 10))  # (minutes, codes): limits guessing as well as cost

# the newest recorded phone per customer decides who may see what; correcting it removes access at once
OWN = """SELECT application_id, full_name FROM (
             SELECT DISTINCT ON (application_id) application_id, full_name, phone
             FROM customer_details ORDER BY application_id, id DESC) latest
         WHERE phone = %s"""


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class PortalStore:
    """Mixed into PostgresStore, which provides _run."""

    def customers_with_phone(self, phone: str) -> list[dict]:
        return self._run(lambda c: c.execute(OWN, (phone,)).fetchall())

    def save_code(self, phone: str, code: str) -> bool:
        """False if this phone has had too many codes."""
        def work(c):
            c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"code:{phone}",))
            c.execute("DELETE FROM customer_codes WHERE created_at < now() - interval '1 day'")
            for minutes, most in MOST_CODES:
                sent = c.execute("""SELECT count(*) AS n FROM customer_codes
                                    WHERE phone = %s AND created_at > now() - make_interval(mins => %s)""",
                                 (phone, minutes)).fetchone()["n"]
                if sent >= most:
                    return False
            c.execute("""INSERT INTO customer_codes (phone, code_hash, expires_at)
                         VALUES (%s, %s, now() + make_interval(mins => %s))""",
                      (phone, _hash(f"{phone}:{code}"), CODE_MINUTES))
            return True

        return self._run(work)

    def use_code(self, phone: str, code: str) -> bool:
        """Only the newest code works, once, and each try is counted."""
        def work(c):
            found = c.execute(
                """UPDATE customer_codes SET attempts = attempts + 1
                   WHERE id = (SELECT max(id) FROM customer_codes WHERE phone = %s)
                     AND NOT used AND attempts < %s AND expires_at > now()
                   RETURNING id, code_hash""", (phone, CODE_TRIES)).fetchone()
            if not found or not secrets.compare_digest(found["code_hash"], _hash(f"{phone}:{code}")):
                return False
            return bool(c.execute("UPDATE customer_codes SET used = true WHERE id = %s AND NOT used RETURNING 1",
                                  (found["id"],)).fetchone())

        return self._run(work)

    def start_customer_session(self, phone: str) -> str:
        token = secrets.token_urlsafe(32)

        def work(c):
            c.execute("DELETE FROM customer_sessions WHERE expires_at < now()")
            c.execute("""INSERT INTO customer_sessions (token_hash, phone, expires_at)
                         VALUES (%s, %s, now() + make_interval(mins => %s))""",
                      (_hash(token), phone, SESSION_MINUTES))

        self._run(work)
        return token

    def customer_phone(self, token: str) -> str | None:
        row = self._run(lambda c: c.execute(
            "SELECT phone FROM customer_sessions WHERE token_hash = %s AND expires_at > now()",
            (_hash(token),)).fetchone())
        return row and row["phone"]

    def end_customer_session(self, token: str) -> None:
        self._run(lambda c: c.execute("DELETE FROM customer_sessions WHERE token_hash = %s", (_hash(token),)))

    def loans_of(self, application_ids: list[int]) -> list[UUID]:
        return [row["id"] for row in self._run(lambda c: c.execute(
            "SELECT id FROM loans WHERE application_id = ANY(%s) ORDER BY created_at DESC",
            (application_ids,)).fetchall())]

    def accept_offer(self, offer_id: UUID) -> None:
        self._run(lambda c: c.execute(
            "INSERT INTO offer_acceptances (offer_id) VALUES (%s) ON CONFLICT DO NOTHING", (offer_id,)))
