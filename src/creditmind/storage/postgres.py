"""PostgreSQL audit store."""
import atexit
import threading
from uuid import UUID

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from creditmind.storage import migrate
from creditmind.storage.assistant import AssistantStore
from creditmind.storage.customers import CustomerStore
from creditmind.storage.errors import Refused, StorageError
from creditmind.storage.lending import LendingStore
from creditmind.storage.portal import PortalStore
from creditmind.storage.identity import IdentityStore
from creditmind.storage.mpesa import MpesaStore
from creditmind.storage.staff import StaffStore
from creditmind.storage.fraud import FraudStore

APP_ROLE = "creditmind_app"

# what the running API may do: it cannot change the tables or the audit trail, nor delete or
# rename accounts, nor switch a disabled one back on. It may create accounts and change roles,
# for the administrator's screen.
GRANTS = f"""
GRANT USAGE ON SCHEMA public TO {APP_ROLE};
GRANT SELECT ON schema_migrations TO {APP_ROLE};
GRANT SELECT, INSERT ON assessments, decisions TO {APP_ROLE};
GRANT SELECT ON users TO {APP_ROLE};
GRANT INSERT (username, password_hash, role, must_change_password) ON users TO {APP_ROLE};
GRANT UPDATE (failed_attempts, locked_until, password_hash, totp_secret, totp_enabled,
              totp_last_step, recovery_codes, active,
              role, removed_at, must_change_password) ON users TO {APP_ROLE};
GRANT SELECT, INSERT, UPDATE, DELETE ON sessions TO {APP_ROLE};
GRANT SELECT, INSERT ON auth_events TO {APP_ROLE};  -- read for last sign-in times
GRANT SELECT, INSERT ON consent_events, reviews, notices, outcomes TO {APP_ROLE};
GRANT SELECT, INSERT ON offers, loans, payments, ledger_entries, loan_notes TO {APP_ROLE};
GRANT SELECT, INSERT ON mpesa_requests, mpesa_events, customer_details, offer_acceptances TO {APP_ROLE};
GRANT SELECT, INSERT ON identity_checks, phone_confirmations TO {APP_ROLE};
GRANT SELECT, INSERT ON assistant_questions, assistant_answers TO {APP_ROLE};
GRANT SELECT, INSERT ON phone_change_requests, phone_change_answers TO {APP_ROLE};
GRANT SELECT, INSERT ON fraud_reviews, refused_id_checks TO {APP_ROLE};
GRANT SELECT, INSERT, UPDATE, DELETE ON customer_codes, customer_sessions TO {APP_ROLE};
"""


# someone asked for a review of this application and nobody has decided since
OPEN_REVIEW = """EXISTS (
    SELECT 1 FROM reviews r JOIN assessments ra ON ra.id = r.assessment_id
    WHERE ra.application_id = {application} AND NOT EXISTS (
        SELECT 1 FROM decisions d JOIN assessments da ON da.id = d.assessment_id
        WHERE da.application_id = ra.application_id AND d.created_at > r.created_at))"""


# Opening a connection costs far more than a query (about 50 ms on Windows), so they are reused.
_pools: dict[str, ConnectionPool] = {}
_pools_lock = threading.Lock()


def _pool(url: str) -> ConnectionPool:
    with _pools_lock:
        if url not in _pools:
            _pools[url] = ConnectionPool(
                url, min_size=2, max_size=10, timeout=5, open=True,
                kwargs={"row_factory": dict_row, "connect_timeout": 5},
                # replace a connection the database has dropped, e.g. after a restart
                check=ConnectionPool.check_connection)
        return _pools[url]


@atexit.register
def close_pools() -> None:
    with _pools_lock:
        while _pools:
            _pools.popitem()[1].close()


class PostgresStore(LendingStore, MpesaStore, CustomerStore, PortalStore, IdentityStore, AssistantStore,
                    StaffStore, FraudStore):

    def __init__(self, url: str):
        self.url = url

    def _run(self, work):
        # one short transaction per call, committed when the block ends
        try:
            with _pool(self.url).connection() as connection:
                return work(connection)
        except psycopg.Error as error:
            raise StorageError(str(error)) from error

    def create_tables(self) -> list[int]:
        """Apply missing migrations, as the database owner. Returns their numbers."""
        try:
            return migrate.migrate(self.url)
        except psycopg.Error as error:
            raise StorageError(str(error)) from error

    def schema_is_current(self) -> bool:
        """False if the database is behind (or ahead of) this code."""
        applied = self._run(lambda c: c.execute("SELECT version, sha256 FROM schema_migrations").fetchall())
        try:
            return not migrate.pending({row["version"]: row["sha256"] for row in applied}, migrate.load())
        except migrate.MigrationError:
            return False

    def create_app_role(self, password: str) -> None:
        """Create or update the restricted login the API uses. Run as the database owner."""
        def work(c):
            found = c.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (APP_ROLE,)).fetchone()
            verb = sql.SQL("ALTER" if found else "CREATE")
            c.execute(sql.SQL("{} ROLE {} LOGIN PASSWORD {}").format(
                verb, sql.Identifier(APP_ROLE), sql.Literal(password)))
            c.execute(GRANTS)

        self._run(work)

    # accounts: used by the API

    def register_attempt(self, username: str, max_failures: int, lock_minutes: int) -> dict | None:
        """Count a sign-in attempt. None if unknown, disabled or locked."""
        counted = "CASE WHEN locked_until IS NULL THEN failed_attempts + 1 ELSE 1 END"
        return self._run(lambda c: c.execute(
            f"""UPDATE users SET failed_attempts = {counted},
                   locked_until = CASE WHEN {counted} >= %s THEN now() + make_interval(mins => %s) END
               WHERE username = %s AND active AND (locked_until IS NULL OR locked_until <= now())
               RETURNING password_hash, role, totp_secret, totp_enabled, must_change_password""",
            (max_failures, lock_minutes, username),
        ).fetchone())

    def clear_attempts(self, username: str) -> None:
        self._run(lambda c: c.execute(
            "UPDATE users SET failed_attempts = 0, locked_until = NULL WHERE username = %s", (username,)))

    def create_session(self, token_hash: str, username: str, hours: int) -> None:
        def work(c):
            c.execute("DELETE FROM sessions WHERE expires_at <= now()")
            c.execute("""INSERT INTO sessions (token_hash, username, expires_at)
                         VALUES (%s, %s, now() + make_interval(hours => %s))""",
                      (token_hash, username, hours))

        self._run(work)

    def touch_session(self, token_hash: str, idle_minutes: int) -> dict | None:
        return self._run(lambda c: c.execute(
            """UPDATE sessions s SET last_seen = now() FROM users u
               WHERE s.token_hash = %s AND u.username = s.username AND u.active
                 AND s.expires_at > now() AND s.last_seen > now() - make_interval(mins => %s)
               RETURNING u.username, u.role, u.totp_enabled, u.must_change_password""",
            (token_hash, idle_minutes),
        ).fetchone())

    def delete_session(self, token_hash: str) -> None:
        self._run(lambda c: c.execute("DELETE FROM sessions WHERE token_hash = %s", (token_hash,)))

    def record_event(self, username: str, event: str) -> None:
        self._run(lambda c: c.execute(
            "INSERT INTO auth_events (username, event) VALUES (%s, %s)", (username, event)))

    def delete_other_sessions(self, username: str, keep_hash: str) -> None:
        self._run(lambda c: c.execute(
            "DELETE FROM sessions WHERE username = %s AND token_hash <> %s", (username, keep_hash)))

    def set_password(self, username: str, password_hash: str) -> None:
        self._run(lambda c: c.execute(
            "UPDATE users SET password_hash = %s, must_change_password = false WHERE username = %s", (password_hash, username)))

    def set_totp(self, username: str, secret: str | None, enabled: bool, recovery: list[str]) -> None:
        self._run(lambda c: c.execute(
            """UPDATE users SET totp_secret = %s, totp_enabled = %s, recovery_codes = %s::text[],
                   totp_last_step = NULL WHERE username = %s""",
            (secret, enabled, recovery, username)))

    def pending_totp(self, username: str) -> str | None:
        row = self._run(lambda c: c.execute(
            "SELECT totp_secret FROM users WHERE username = %s AND NOT totp_enabled", (username,)
        ).fetchone())
        return row and row["totp_secret"]

    def use_totp_step(self, username: str, step: int) -> bool:
        """False if this code, or a later one, was already used."""
        return bool(self._run(lambda c: c.execute(
            """UPDATE users SET totp_last_step = %s
               WHERE username = %s AND coalesce(totp_last_step, 0) < %s RETURNING 1""",
            (step, username, step)).fetchone()))

    def use_recovery_code(self, username: str, code_hash: str) -> bool:
        return bool(self._run(lambda c: c.execute(
            """UPDATE users SET recovery_codes = array_remove(recovery_codes, %s)
               WHERE username = %s AND %s = ANY(recovery_codes) RETURNING 1""",
            (code_hash, username, code_hash)).fetchone()))

    # accounts: administration, needs the database owner

    def reset_two_step(self, username: str) -> bool:
        """For a lost phone. Ends the user's sessions."""
        def work(c):
            changed = c.execute(
                """UPDATE users SET totp_secret = NULL, totp_enabled = false, totp_last_step = NULL,
                       recovery_codes = '{}' WHERE username = %s RETURNING 1""", (username,)).fetchone()
            if changed:
                c.execute("DELETE FROM sessions WHERE username = %s", (username,))
                c.execute("INSERT INTO auth_events (username, event) VALUES (%s, 'two_step_reset')",
                          (username,))
            return bool(changed)

        return self._run(work)

    def add_user(self, username: str, password_hash: str, role: str, actor: str | None = None,
                 must_change: bool = False) -> bool:
        """False if the name is taken, by an account in use or one since removed."""
        def work(c):
            added = c.execute(
                """INSERT INTO users (username, password_hash, role, must_change_password)
                   VALUES (%s, %s, %s, %s) ON CONFLICT (username) DO NOTHING RETURNING username""",
                (username, password_hash, role, must_change)).fetchone()
            if added:
                event = f"account_created_as_{role}" + (f"_by:{actor}" if actor else "")
                c.execute("INSERT INTO auth_events (username, event) VALUES (%s, %s)", (username, event))
            return bool(added)

        return self._run(work)

    def disable_user(self, username: str, actor: str) -> bool:
        """What an administrator may do from the dashboard. Ends the user's sessions."""
        def work(c):
            changed = c.execute("UPDATE users SET active = false WHERE username = %s AND active RETURNING 1",
                                (username,)).fetchone()
            if changed:
                c.execute("DELETE FROM sessions WHERE username = %s", (username,))
                c.execute("INSERT INTO auth_events (username, event) VALUES (%s, %s)",
                          (username, f"account_disabled_by:{actor}"))
            return bool(changed)

        return self._run(work)

    def set_role(self, username: str, role: str, actor: str) -> bool:
        """Ends the user's sessions, so the new role applies from their next sign-in."""
        def work(c):
            changed = c.execute("UPDATE users SET role = %s WHERE username = %s AND removed_at IS NULL RETURNING 1",
                                (role, username)).fetchone()
            if changed:
                c.execute("DELETE FROM sessions WHERE username = %s", (username,))
                c.execute("INSERT INTO auth_events (username, event) VALUES (%s, %s)",
                          (username, f"role_changed_to:{role}_by:{actor}"))
            return bool(changed)

        return self._run(work)

    def remove_user(self, username: str, actor: str) -> bool:
        """Closes an account for good. The row stays, so its history keeps its name."""
        def work(c):
            changed = c.execute("""UPDATE users SET active = false, removed_at = now()
                                   WHERE username = %s AND removed_at IS NULL RETURNING 1""",
                                (username,)).fetchone()
            if changed:
                c.execute("DELETE FROM sessions WHERE username = %s", (username,))
                c.execute("INSERT INTO auth_events (username, event) VALUES (%s, %s)",
                          (username, f"account_removed_by:{actor}"))
            return bool(changed)

        return self._run(work)

    def change_user(self, username: str, *, password_hash: str | None = None,
                    active: bool | None = None, role: str | None = None) -> bool:
        """Reset a password, change a role, or enable or disable. Ends the user's sessions."""
        def work(c):
            changed = c.execute(
                """UPDATE users SET password_hash = coalesce(%s, password_hash), role = coalesce(%s, role),
                       active = coalesce(%s, active), failed_attempts = 0, locked_until = NULL,
                       removed_at = CASE WHEN %s THEN NULL ELSE removed_at END
                   WHERE username = %s RETURNING username""",
                (password_hash, role, active, bool(active), username)).fetchone()
            if changed:
                event = ("password_reset" if password_hash else f"role_changed_to:{role}" if role else
                         "account_enabled" if active else "account_disabled")
                c.execute("DELETE FROM sessions WHERE username = %s", (username,))
                c.execute("INSERT INTO auth_events (username, event) VALUES (%s, %s)", (username, event))
            return bool(changed)

        return self._run(work)

    def list_users(self) -> list[dict]:
        return self._run(lambda c: c.execute(
            """SELECT username, role, active, totp_enabled, locked_until > now() AS locked,
                      removed_at IS NOT NULL AS removed
               FROM users ORDER BY username"""
        ).fetchall())

    def save_assessment(self, actor: str, inputs: dict, result: dict,
                        consent_reference: str | None = None) -> str:
        application = inputs["SK_ID_CURR"]

        def work(c):
            if consent_reference:
                events = [row["event"] for row in c.execute(
                    "SELECT event FROM consent_events WHERE application_id = %s AND reference = %s",
                    (application, consent_reference))]
                if "withdrawn" in events:
                    raise Refused("Consent under that reference was withdrawn. Record a new consent form.")
                if not events:
                    c.execute("""INSERT INTO consent_events (application_id, reference, event, recorded_by)
                                 VALUES (%s, %s, 'given', %s)""", (application, consent_reference, actor))
            return str(c.execute(
                """INSERT INTO assessments (created_by, application_id, model_version, policy_version,
                       policy_sha256, status, inputs, result, consent_reference)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (actor, application, result["model_version"], result["policy_version"],
                 result["policy_sha256"], result["status"], Jsonb(inputs), Jsonb(result), consent_reference),
            ).fetchone()["id"])

        return self._run(work)

    def withdraw_consent(self, application_id: int, reference: str, actor: str) -> bool:
        """False if no such consent was ever given."""
        return bool(self._run(lambda c: c.execute(
            """INSERT INTO consent_events (application_id, reference, event, recorded_by)
               SELECT application_id, reference, 'withdrawn', %s FROM consent_events
               WHERE application_id = %s AND reference = %s AND event = 'given' LIMIT 1
               RETURNING 1""",
            (actor, application_id, reference)).fetchone()))

    def get_assessment(self, assessment_id: UUID) -> dict | None:
        def work(c):
            record = c.execute("SELECT * FROM assessments WHERE id = %s", (assessment_id,)).fetchone()
            if record:
                application = record["application_id"]
                record["decisions"] = c.execute(
                    """SELECT created_at, decided_by, decision, reason
                       FROM decisions WHERE assessment_id = %s ORDER BY id""",
                    (assessment_id,)).fetchall()
                record["reviews"] = c.execute(
                    """SELECT r.created_at, r.recorded_by, r.statement
                       FROM reviews r JOIN assessments a ON a.id = r.assessment_id
                       WHERE a.application_id = %s ORDER BY r.id""", (application,)).fetchall()
                record["review_open"] = c.execute(
                    f"SELECT {OPEN_REVIEW.format(application='%s')} AS open", (application,)
                ).fetchone()["open"]
                record["outcomes"] = c.execute(
                    """SELECT created_at, outcome, recorded_by FROM outcomes
                       WHERE application_id = %s ORDER BY id""", (application,)).fetchall()
                record["offers"] = c.execute(
                    """SELECT o.*, l.id AS loan_id FROM offers o LEFT JOIN loans l ON l.offer_id = o.id
                       WHERE o.assessment_id = %s ORDER BY o.created_at""", (assessment_id,)).fetchall()
                record["consent_withdrawn"] = bool(c.execute(
                    """SELECT 1 FROM consent_events
                       WHERE application_id = %s AND reference = %s AND event = 'withdrawn'""",
                    (application, record["consent_reference"])).fetchone())
            return record

        return self._run(work)

    def request_review(self, assessment_id: UUID, actor: str, statement: str) -> bool:
        """False if there is no such assessment."""
        def work(c):
            found = c.execute("SELECT application_id FROM assessments WHERE id = %s",
                              (assessment_id,)).fetchone()
            if not found:
                return False
            state = c.execute(
                f"""SELECT {OPEN_REVIEW.format(application='%(application)s')} AS open,
                       EXISTS (SELECT 1 FROM decisions WHERE assessment_id = %(id)s) AS decided""",
                {"application": found["application_id"], "id": assessment_id}).fetchone()
            if not state["decided"]:
                raise Refused("There is no decision to review yet.")
            if state["open"]:
                raise Refused("A review of this application is already open.")
            c.execute("INSERT INTO reviews (assessment_id, recorded_by, statement) VALUES (%s, %s, %s)",
                      (assessment_id, actor, statement))
            return True

        return self._run(work)

    def save_notice(self, assessment_id: UUID, actor: str, content: dict) -> None:
        self._run(lambda c: c.execute(
            "INSERT INTO notices (assessment_id, issued_by, content) VALUES (%s, %s, %s)",
            (assessment_id, actor, Jsonb(content))))

    def list_assessments(self, limit: int = 50, awaiting: bool = False,
                         application_id: int | None = None, review: bool = False) -> list[dict]:
        """Newest first, without the applicant's inputs.

        awaiting: only applications whose latest assessment has no decision yet.
        """
        latest = awaiting or review
        latest_only = "DISTINCT ON (a.application_id)" if latest else ""
        inner_order = "ORDER BY a.application_id, a.created_at DESC" if latest else ""
        keep = ("WHERE " + OPEN_REVIEW.format(application="listed.application_id") if review
                else "WHERE decision IS NULL" if awaiting else "")
        return self._run(lambda c: c.execute(
            f"""SELECT * FROM (
                   SELECT {latest_only} a.id, a.created_at, a.created_by, a.application_id, a.status,
                          (a.result -> 'model' ->> 'probability_of_default')::float AS probability,
                          (SELECT d.decision FROM decisions d WHERE d.assessment_id = a.id
                           ORDER BY d.id DESC LIMIT 1) AS decision
                   FROM assessments a
                   WHERE %(application)s::bigint IS NULL OR a.application_id = %(application)s
                   {inner_order}) listed
               {keep} ORDER BY created_at DESC LIMIT %(limit)s""",
            {"application": application_id, "limit": limit},
        ).fetchall())

    def overview(self, days: int) -> dict:
        """Counts applications, not repeat assessments: each one's latest result."""
        return self._run(lambda c: c.execute(
            """WITH latest AS (
                   SELECT DISTINCT ON (a.application_id) a.status, a.created_at,
                          (a.result -> 'model' ->> 'probability_of_default')::float AS p,
                          (SELECT d.decision FROM decisions d WHERE d.assessment_id = a.id
                           ORDER BY d.id DESC LIMIT 1) AS decision
                   FROM assessments a ORDER BY a.application_id, a.created_at DESC),
               recent AS (SELECT * FROM latest WHERE created_at >= now() - make_interval(days => %s))
               SELECT
                   (SELECT count(DISTINCT a.application_id) FROM assessments a WHERE EXISTS (
                        SELECT 1 FROM reviews r WHERE r.assessment_id = a.id AND NOT EXISTS (
                            SELECT 1 FROM decisions d JOIN assessments da ON da.id = d.assessment_id
                            WHERE da.application_id = a.application_id AND d.created_at > r.created_at))
                   ) AS open_reviews,
                   (SELECT count(*) FROM latest WHERE decision IS NULL) AS awaiting,
                   (SELECT count(*) FROM latest WHERE decision IS NULL AND status = 'needs_review')
                       AS awaiting_review,
                   count(*) AS assessed,
                   count(*) FILTER (WHERE status = 'needs_review') AS needs_review,
                   count(*) FILTER (WHERE decision = 'approve') AS approve,
                   count(*) FILTER (WHERE decision = 'decline') AS decline,
                   count(*) FILTER (WHERE decision = 'refer') AS refer,
                   count(*) FILTER (WHERE p < 0.05) AS under_5,
                   count(*) FILTER (WHERE p >= 0.05 AND p < 0.10) AS from_5,
                   count(*) FILTER (WHERE p >= 0.10 AND p < 0.20) AS from_10,
                   count(*) FILTER (WHERE p >= 0.20) AS from_20,
                   count(*) FILTER (WHERE p IS NULL) AS no_score
               FROM recent""",
            (days,),
        ).fetchone())

    def dashboard_assessments(self, days: int) -> list[dict]:
        """The latest assessment of each application in the period, newest first, with what the dashboard shows."""
        return self._run(lambda c: c.execute(
            """SELECT * FROM (
                   SELECT DISTINCT ON (a.application_id) a.id, a.application_id, a.created_at, a.status,
                          (a.result -> 'model' ->> 'probability_of_default')::float AS probability,
                          a.result -> 'explanation' -> 'increases_risk' AS factors,
                          (a.inputs ->> 'AMT_CREDIT')::float AS amount,
                          (SELECT d.decision FROM decisions d WHERE d.assessment_id = a.id
                           ORDER BY d.id DESC LIMIT 1) AS decision,
                          (SELECT full_name FROM customer_details x WHERE x.application_id = a.application_id
                           ORDER BY x.id DESC LIMIT 1) AS full_name
                   FROM assessments a WHERE a.created_at >= now() - make_interval(days => %s)
                   ORDER BY a.application_id, a.created_at DESC) latest
               ORDER BY created_at DESC""", (days,)).fetchall())

    def governance_assessments(self, days: int) -> list[dict]:
        """The latest assessment of each application in the period: age, score and decision only."""
        return self._run(lambda c: c.execute(
            """SELECT DISTINCT ON (a.application_id) a.status,
                      (a.result -> 'model' ->> 'probability_of_default')::float AS probability,
                      -(a.inputs ->> 'DAYS_BIRTH')::float / 365.25 AS age,
                      (SELECT d.decision FROM decisions d WHERE d.assessment_id = a.id
                       ORDER BY d.id DESC LIMIT 1) AS decision
               FROM assessments a WHERE a.created_at >= now() - make_interval(days => %s)
               ORDER BY a.application_id, a.created_at DESC""", (days,)).fetchall())

    def monitoring_records(self, model_version: str, days: int) -> list[dict]:
        """The latest assessment of each application, so retries do not count twice."""
        return self._run(lambda c: c.execute(
            """SELECT DISTINCT ON (a.application_id) a.inputs, a.result,
                      (SELECT d.decision FROM decisions d WHERE d.assessment_id = a.id
                       ORDER BY d.id DESC LIMIT 1) AS decision
               FROM assessments a
               WHERE a.model_version = %s AND a.inputs <> '{}'::jsonb AND a.created_at >= now() - make_interval(days => %s)
               ORDER BY a.application_id, a.created_at DESC""",
            (model_version, days),
        ).fetchall())

    def save_decision(self, assessment_id: UUID, actor: str, decision: str, reason: str) -> dict | None:
        """Returns None if there is no such assessment."""
        def work(c):
            found = c.execute("SELECT application_id FROM assessments WHERE id = %s",
                              (assessment_id,)).fetchone()
            if not found:
                return None
            # a review goes to someone who has not decided this application before
            blocked = c.execute(
                f"""SELECT {OPEN_REVIEW.format(application='%(application)s')} AND EXISTS (
                        SELECT 1 FROM decisions d JOIN assessments a ON a.id = d.assessment_id
                        WHERE a.application_id = %(application)s AND d.decided_by = %(actor)s) AS blocked""",
                {"application": found["application_id"], "actor": actor}).fetchone()["blocked"]
            if blocked:
                raise Refused("A review was requested. Someone who has not decided this application "
                              "before must decide it.")
            return c.execute(
                """INSERT INTO decisions (assessment_id, decided_by, decision, reason)
                   VALUES (%s, %s, %s, %s) RETURNING created_at, decided_by, decision, reason""",
                (assessment_id, actor, decision, reason)).fetchone()

        return self._run(work)

    def save_outcome(self, assessment_id: UUID, actor: str, outcome: str) -> bool:
        """False if there is no such assessment."""
        def work(c):
            found = c.execute(
                """SELECT application_id, (SELECT decision FROM decisions d WHERE d.assessment_id = a.id
                                           ORDER BY d.id DESC LIMIT 1) AS decision
                   FROM assessments a WHERE id = %s""", (assessment_id,)).fetchone()
            if not found:
                return False
            if found["decision"] != "approve":
                raise Refused("Only an approved loan has a repayment outcome.")
            c.execute("""INSERT INTO outcomes (application_id, assessment_id, outcome, recorded_by)
                         VALUES (%s, %s, %s, %s)""", (found["application_id"], assessment_id, outcome, actor))
            return True

        return self._run(work)

    def outcome_records(self) -> list[dict]:
        """The newest outcome of each loan, with the score it was approved on."""
        return self._run(lambda c: c.execute(
            """SELECT DISTINCT ON (o.application_id) o.outcome,
                      (a.result -> 'model' ->> 'probability_of_default')::float AS probability
               FROM outcomes o JOIN assessments a ON a.id = o.assessment_id
               ORDER BY o.application_id, o.id DESC""").fetchall())

    def register(self, limit: int = 10_000) -> list[dict]:
        """One row per decision, without applicant data or free text."""
        return self._run(lambda c: c.execute(
            """SELECT a.application_id, a.created_at AS assessed_at, a.created_by AS assessed_by,
                      a.model_version, a.policy_version, a.status,
                      (a.result -> 'model' ->> 'probability_of_default')::float AS probability,
                      d.decision, d.decided_by, d.created_at AS decided_at
               FROM assessments a LEFT JOIN decisions d ON d.assessment_id = a.id
               ORDER BY a.created_at DESC, d.id LIMIT %s""", (limit,)).fetchall())

    # retention: needs the database owner

    def find_older_than(self, days: int) -> list[int]:
        """Applications whose newest assessment is that old and not yet erased."""
        return [row["application_id"] for row in self._run(lambda c: c.execute(
            """SELECT application_id FROM assessments GROUP BY application_id
               HAVING max(created_at) < now() - make_interval(days => %s)
                  AND bool_or(inputs <> '{}'::jsonb)
                  AND application_id NOT IN (SELECT application_id FROM loans)
               ORDER BY application_id""", (days,)).fetchall())]

    def erase_application(self, application_id: int, reason: str) -> int:
        """Remove personal data; keep who decided what and when. Returns assessments changed.

        The append-only guards are lifted only inside this one transaction.
        """
        guarded = {"assessments": "assessments_append_only", "decisions": "decisions_append_only",
                   "reviews": "reviews_append_only", "notices": "notices_append_only",
                   "outcomes": "outcomes_append_only", "offers": "offers_append_only",
                   "customer_details": "customer_details_append_only",
                   "identity_checks": "identity_checks_append_only",
                   "assistant_questions": "assistant_questions_append_only",
                   "assistant_answers": "assistant_answers_append_only",
                   "phone_change_requests": "phone_change_requests_append_only",
                   "phone_change_answers": "phone_change_answers_append_only",
                   "fraud_reviews": "fraud_reviews_append_only",
                   "refused_id_checks": "refused_id_checks_append_only"}
        ids = "(SELECT id FROM assessments WHERE application_id = %s)"

        def work(c):
            if c.execute("SELECT 1 FROM loans WHERE application_id = %s", (application_id,)).fetchone():
                raise Refused(f"Application {application_id} has a loan. Its records must be kept.")
            for table, trigger in guarded.items():
                c.execute(f"ALTER TABLE {table} DISABLE TRIGGER {trigger}")
            c.execute("DELETE FROM outcomes WHERE application_id = %s", (application_id,))
            c.execute("""DELETE FROM phone_confirmations WHERE phone IN (
                             SELECT phone FROM customer_details WHERE application_id = %s)""", (application_id,))
            c.execute("DELETE FROM customer_details WHERE application_id = %s", (application_id,))
            c.execute("""DELETE FROM phone_change_answers WHERE request_id IN (
                             SELECT id FROM phone_change_requests WHERE application_id = %s)""", (application_id,))
            c.execute("DELETE FROM phone_change_requests WHERE application_id = %s", (application_id,))
            c.execute("DELETE FROM identity_checks WHERE application_id = %s", (application_id,))
            c.execute("DELETE FROM refused_id_checks WHERE %s IN (application_id, other_application_id)",
                      (application_id,))
            c.execute("UPDATE fraud_reviews SET note = '[erased]' WHERE %s = ANY(application_ids)", (application_id,))
            c.execute("""DELETE FROM assistant_answers WHERE question_id IN (
                             SELECT id FROM assistant_questions WHERE application_id = %s)""", (application_id,))
            c.execute("DELETE FROM assistant_questions WHERE application_id = %s", (application_id,))
            c.execute("UPDATE offers SET affordability = '{}'::jsonb WHERE application_id = %s", (application_id,))
            changed = c.execute(
                """UPDATE assessments SET inputs = '{}'::jsonb,
                       result = (result - 'explanation') || jsonb_build_object('checks', '[]'::jsonb,
                                'warnings', '[]'::jsonb, 'model', NULL)
                   WHERE application_id = %s""", (application_id,)).rowcount
            c.execute(f"UPDATE decisions SET reason = '[erased]' WHERE assessment_id IN {ids}", (application_id,))
            c.execute(f"UPDATE reviews SET statement = '[erased]' WHERE assessment_id IN {ids}", (application_id,))
            c.execute(f"UPDATE notices SET content = '{{}}'::jsonb WHERE assessment_id IN {ids}", (application_id,))
            for table, trigger in guarded.items():
                c.execute(f"ALTER TABLE {table} ENABLE TRIGGER {trigger}")
            if changed:
                c.execute("INSERT INTO erasures (application_id, reason) VALUES (%s, %s)",
                          (application_id, reason))
            return changed

        return self._run(work)
