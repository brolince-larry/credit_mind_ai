"""The lending tables. Rules live in creditmind.lending; this applies them inside one transaction."""
from datetime import date, timedelta
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from creditmind.lending import book
from creditmind.mpesa.service import status
from creditmind.storage.errors import Refused
from creditmind.storage.mpesa import REQUESTS

LOANS = """SELECT l.*, o.assessment_id, o.terms,
                  coalesce((SELECT sum(p.amount) FROM payments p WHERE p.loan_id = l.id), 0)::bigint AS paid
           FROM loans l JOIN offers o ON o.id = l.offer_id"""


def _with_state(loan: dict, today: date) -> dict:
    return loan | book.state(loan["schedule"], loan["paid"], today)


def _post(c, loan_id, entries) -> None:
    transaction = uuid4()
    for account, amount in entries:
        c.execute("INSERT INTO ledger_entries (txn_id, loan_id, account, amount) VALUES (%s, %s, %s, %s)",
                  (transaction, loan_id, account, amount))


def _lock(c, key: str) -> None:
    """Two requests about the same thing wait for each other until commit."""
    c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))


def _must_be_lendable(c, assessment_id: UUID) -> dict | None:
    found = c.execute(
        """SELECT a.application_id, a.inputs, a.consent_reference,
                  (SELECT decision FROM decisions d WHERE d.assessment_id = a.id ORDER BY d.id DESC LIMIT 1) AS decision,
                  EXISTS (SELECT 1 FROM consent_events e WHERE e.application_id = a.application_id
                          AND e.reference = a.consent_reference AND e.event = 'withdrawn') AS withdrawn,
                  EXISTS (SELECT 1 FROM reviews r JOIN assessments ra ON ra.id = r.assessment_id
                          WHERE ra.application_id = a.application_id AND NOT EXISTS (
                              SELECT 1 FROM decisions d JOIN assessments da ON da.id = d.assessment_id
                              WHERE da.application_id = a.application_id AND d.created_at > r.created_at)) AS review
           FROM assessments a WHERE a.id = %s""", (assessment_id,)).fetchone()
    if not found:
        return None
    if found["decision"] != "approve":
        raise Refused("Only an approved application can be offered a loan.")
    if found["withdrawn"]:
        raise Refused("The applicant withdrew consent.")
    if found["review"]:
        raise Refused("A review of this application is open. Decide it first.")
    return found


def _no_open_loan(c, application_id: int) -> None:
    for loan in c.execute(LOANS + " WHERE l.application_id = %s", (application_id,)).fetchall():
        if loan["paid"] < sum(row["amount"] for row in loan["schedule"]):
            raise Refused("This applicant already has a loan that is not repaid.")


class LendingStore:
    """Mixed into PostgresStore, which provides _run."""

    def save_offer(self, assessment_id: UUID, actor: str, terms: dict, affordability: dict,
                   valid_days: int) -> dict | None:
        """None if there is no such assessment."""
        def work(c):
            found = _must_be_lendable(c, assessment_id)
            if found is None:
                return None
            _no_open_loan(c, found["application_id"])
            assessed = found["inputs"].get("AMT_CREDIT")
            if assessed is not None and terms["principal"] > assessed * 100:
                raise Refused("The loan is larger than the amount that was assessed. Assess it again.")
            return c.execute(
                """INSERT INTO offers (assessment_id, application_id, created_by, expires_on, terms, affordability)
                   VALUES (%s, %s, %s, %s, %s, %s) RETURNING *""",
                (assessment_id, found["application_id"], actor, date.today() + timedelta(days=valid_days),
                 Jsonb(terms), Jsonb(affordability))).fetchone()

        return self._run(work)

    def pending_offers(self) -> list[dict]:
        """Saved offers that could still be disbursed: the newest per application."""
        return self._run(lambda c: c.execute(
            """SELECT DISTINCT ON (o.application_id) o.id, o.assessment_id, o.application_id, o.created_by,
                      o.expires_on, o.terms,
                      (SELECT accepted_at FROM offer_acceptances x WHERE x.offer_id = o.id) AS accepted_at
               FROM offers o
               WHERE o.expires_on >= current_date
                 AND NOT EXISTS (SELECT 1 FROM loans l WHERE l.offer_id = o.id
                                 OR (l.application_id = o.application_id AND l.created_at > o.created_at))
                 AND (SELECT decision FROM decisions d WHERE d.assessment_id = o.assessment_id
                      ORDER BY d.id DESC LIMIT 1) = 'approve'
               ORDER BY o.application_id, o.created_at DESC""").fetchall())

    def get_offer(self, offer_id: UUID) -> dict | None:
        return self._run(lambda c: c.execute("SELECT * FROM offers WHERE id = %s", (offer_id,)).fetchone())

    def disburse(self, offer_id: UUID, actor: str, agreement: str, reference: str, schedule: list[dict],
                 disbursed_on: date) -> str:
        def work(c):
            offer = c.execute("SELECT * FROM offers WHERE id = %s", (offer_id,)).fetchone()
            _lock(c, f"application:{offer['application_id']}")
            _must_be_lendable(c, offer["assessment_id"])
            # two people: whoever approved or offered cannot also release the money
            if actor == offer["created_by"] or c.execute(
                    """SELECT 1 FROM decisions d JOIN assessments a ON a.id = d.assessment_id
                       WHERE a.application_id = %s AND d.decided_by = %s""",
                    (offer["application_id"], actor)).fetchone():
                raise Refused("Someone who did not decide or offer this loan must disburse it.")
            if offer["expires_on"] < disbursed_on:
                raise Refused("The offer has expired. Make a new one.")
            if c.execute("SELECT 1 FROM loans WHERE offer_id = %s", (offer_id,)).fetchone():
                raise Refused("This offer was already accepted.")
            _no_open_loan(c, offer["application_id"])
            if c.execute("SELECT 1 FROM loans WHERE disbursement_reference = %s", (reference,)).fetchone():
                raise Refused("That disbursement reference is already used.")
            principal = offer["terms"]["principal"]
            loan_id = c.execute(
                """INSERT INTO loans (offer_id, application_id, disbursed_by, disbursed_on, agreement_reference,
                       disbursement_reference, principal, schedule)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (offer_id, offer["application_id"], actor, disbursed_on, agreement, reference, principal,
                 Jsonb(schedule))).fetchone()["id"]
            _post(c, loan_id, book.disbursement_entries(principal))
            return str(loan_id)

        return self._run(work)

    def add_payment(self, loan_id: UUID, actor: str, amount: int, reference: str,
                    checkout_id: str | None = None) -> dict | None:
        """Repeating a reference, or an M-PESA request, returns the first payment; it never posts twice."""
        def work(c):
            _lock(c, f"loan:{loan_id}")
            loan = c.execute(LOANS + " WHERE l.id = %s", (loan_id,)).fetchone()
            if not loan:
                return None
            if checkout_id:
                posted = c.execute("SELECT * FROM payments WHERE mpesa_checkout_id = %s", (checkout_id,)).fetchone()
                if posted:
                    return posted | {"duplicate": True}
            _lock(c, f"payment:{reference}")
            earlier = c.execute("SELECT * FROM payments WHERE reference = %s", (reference,)).fetchone()
            if earlier:
                if earlier["loan_id"] == loan["id"] and earlier["amount"] == amount:
                    return earlier | {"duplicate": True}
                raise Refused("That reference was already used for a different payment.")
            balance = sum(row["amount"] for row in loan["schedule"]) - loan["paid"]
            if amount > balance:
                raise Refused(f"That is more than the {balance / 100:,.2f} still owed.")
            payment = c.execute(
                """INSERT INTO payments (loan_id, recorded_by, amount, reference, mpesa_checkout_id)
                   VALUES (%s, %s, %s, %s, %s) RETURNING *""",
                (loan_id, actor, amount, reference, checkout_id)).fetchone()
            _post(c, loan_id, book.ledger_entries(loan["schedule"], loan["paid"], loan["paid"] + amount))
            return payment | {"duplicate": False}

        return self._run(work)

    def reverse_payment(self, payment_id: UUID, actor: str, reason: str) -> dict | None:
        def work(c):
            payment = c.execute("SELECT * FROM payments WHERE id = %s", (payment_id,)).fetchone()
            if not payment:
                return None
            _lock(c, f"loan:{payment['loan_id']}")
            if payment["recorded_by"] == actor:
                raise Refused("Someone other than the person who recorded this payment must reverse it.")
            if payment["reverses"]:
                raise Refused("A reversal cannot be reversed. Record the payment again.")
            if c.execute("SELECT 1 FROM payments WHERE reverses = %s", (payment_id,)).fetchone():
                raise Refused("This payment was already reversed.")
            loan = c.execute(LOANS + " WHERE l.id = %s", (payment["loan_id"],)).fetchone()
            reversal = c.execute(
                """INSERT INTO payments (loan_id, recorded_by, amount, reference, reverses, reason)
                   VALUES (%s, %s, %s, %s, %s, %s) RETURNING *""",
                (loan["id"], actor, -payment["amount"], f"REVERSAL:{payment_id}", payment_id, reason)).fetchone()
            _post(c, loan["id"], book.ledger_entries(loan["schedule"], loan["paid"], loan["paid"] - payment["amount"]))
            return reversal

        return self._run(work)

    def add_loan_note(self, loan_id: UUID, actor: str, kind: str, note: str, promised_on: date | None,
                      promised_amount: int | None = None) -> bool:
        return bool(self._run(lambda c: c.execute(
            """INSERT INTO loan_notes (loan_id, recorded_by, kind, note, promised_on, promised_amount)
               SELECT id, %s, %s, %s, %s, %s FROM loans WHERE id = %s RETURNING 1""",
            (actor, kind, note, promised_on, promised_amount, loan_id)).fetchone()))

    def loans_in_arrears(self) -> list[dict]:
        """Overdue loans with their payments, notes and customer, for the collections queue."""
        loans = [loan for loan in self.list_loans() if loan["status"] == "in_arrears"]
        ids = [loan["id"] for loan in loans]

        def work(c):
            return (
                c.execute("""SELECT p.*, EXISTS (SELECT 1 FROM payments r WHERE r.reverses = p.id) AS reversed
                             FROM payments p WHERE loan_id = ANY(%s) ORDER BY created_at""", (ids,)).fetchall(),
                c.execute("SELECT * FROM loan_notes WHERE loan_id = ANY(%s) ORDER BY id", (ids,)).fetchall(),
                c.execute("""SELECT DISTINCT ON (application_id) application_id, full_name, phone
                             FROM customer_details WHERE application_id = ANY(%s)
                             ORDER BY application_id, id DESC""",
                          ([loan["application_id"] for loan in loans],)).fetchall())

        payments, notes, people = self._run(work)
        people = {row["application_id"]: row for row in people}
        for loan in loans:
            person = people.get(loan["application_id"], {})
            loan |= {"full_name": person.get("full_name"), "phone": person.get("phone"),
                     "payments": [p for p in payments if p["loan_id"] == loan["id"]],
                     "notes": [n for n in notes if n["loan_id"] == loan["id"]]}
        return loans

    def list_loans(self) -> list[dict]:
        """Every loan with where it stands, most overdue first."""
        # worked out in Python on each call; keep daily balances when the book grows large
        today = date.today()
        loans = self._run(lambda c: c.execute(LOANS + " ORDER BY l.created_at DESC").fetchall())
        return sorted((_with_state(loan, today) for loan in loans), key=lambda x: -x["days_overdue"])

    def get_loan(self, loan_id: UUID) -> dict | None:
        def work(c):
            loan = c.execute(LOANS + " WHERE l.id = %s", (loan_id,)).fetchone()
            if not loan:
                return None
            loan = _with_state(loan, date.today())
            loan["payments"] = c.execute(
                """SELECT p.*, EXISTS (SELECT 1 FROM payments r WHERE r.reverses = p.id) AS reversed
                   FROM payments p WHERE loan_id = %s ORDER BY created_at""", (loan_id,)).fetchall()
            loan["mpesa"] = [
                {k: r[k] for k in ("checkout_request_id", "created_at", "requested_by", "phone", "amount")}
                | {"status": status(r)}
                for r in c.execute(REQUESTS + " WHERE r.loan_id = %s ORDER BY r.created_at DESC", (loan_id,))]
            loan["notes"] = c.execute(
                "SELECT * FROM loan_notes WHERE loan_id = %s ORDER BY id", (loan_id,)).fetchall()
            return loan

        return self._run(work)

    def search_payments(self, days: int, method: str, text: str, limit: int) -> dict:
        """Newest first. Totals cover everything that matches, not only the rows returned."""
        like = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        matching = """
            SELECT p.id, p.loan_id, p.created_at, p.amount, p.reference, p.recorded_by, p.reverses, p.reason,
                   l.application_id,
                   CASE WHEN coalesce(o.mpesa_checkout_id, p.mpesa_checkout_id) IS NULL THEN 'staff'
                        ELSE 'mpesa' END AS method,
                   EXISTS (SELECT 1 FROM payments r WHERE r.reverses = p.id) AS reversed,
                   (SELECT full_name FROM customer_details x WHERE x.application_id = l.application_id
                    ORDER BY x.id DESC LIMIT 1) AS full_name
            FROM payments p JOIN loans l ON l.id = p.loan_id LEFT JOIN payments o ON o.id = p.reverses
            WHERE p.created_at >= now() - make_interval(days => %(days)s)"""
        query = f"""WITH found AS ({matching}), kept AS (
                        SELECT * FROM found WHERE (%(method)s = 'all' OR method = %(method)s)
                        AND (%(text)s = '' OR reference ILIKE %(like)s OR full_name ILIKE %(like)s
                             OR application_id::text = %(text)s))"""
        values = {"days": days, "method": method, "text": text, "like": like, "limit": limit}

        def work(c):
            totals = c.execute(query + """ SELECT count(*) AS count,
                    coalesce(sum(amount) FILTER (WHERE amount > 0), 0)::bigint AS received,
                    coalesce(-sum(amount) FILTER (WHERE amount < 0), 0)::bigint AS reversed FROM kept""",
                               values).fetchone()
            rows = c.execute(query + " SELECT * FROM kept ORDER BY created_at DESC LIMIT %(limit)s", values).fetchall()
            return {"totals": totals, "payments": rows}

        return self._run(work)

    def loan_of_payment(self, payment_id: UUID) -> UUID | None:
        row = self._run(lambda c: c.execute("SELECT loan_id FROM payments WHERE id = %s", (payment_id,)).fetchone())
        return row and row["loan_id"]

    def money_movements(self) -> tuple[list[dict], list[dict]]:
        """Every payment, and every ledger entry on an income account, for reports."""
        def work(c):
            return (c.execute("SELECT loan_id, amount, created_at FROM payments").fetchall(),
                    c.execute("""SELECT account, amount, created_at FROM ledger_entries
                                 WHERE account IN ('interest_income', 'fee_income')""").fetchall())

        return self._run(work)

    def trial_balance(self) -> dict:
        return {row["account"]: row["total"] for row in self._run(lambda c: c.execute(
            "SELECT account, sum(amount)::bigint AS total FROM ledger_entries GROUP BY account").fetchall())}
