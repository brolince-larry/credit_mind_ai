"""PostgreSQL audit store."""
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

SCHEMA = Path(__file__).with_name("schema.sql")
APP_ROLE = "creditmind_app"

# what the running API may do: it cannot change the tables or the audit trail, nor create,
# disable or promote accounts
GRANTS = f"""
GRANT USAGE ON SCHEMA public TO {APP_ROLE};
GRANT SELECT, INSERT ON assessments, decisions TO {APP_ROLE};
GRANT SELECT ON users TO {APP_ROLE};
GRANT UPDATE (failed_attempts, locked_until, password_hash, totp_secret, totp_enabled,
              totp_last_step, recovery_codes) ON users TO {APP_ROLE};
GRANT SELECT, INSERT, UPDATE, DELETE ON sessions TO {APP_ROLE};
GRANT INSERT ON auth_events TO {APP_ROLE};
"""


class StorageError(Exception):
    """The database could not be reached or refused the operation."""


class PostgresStore:

    def __init__(self, url: str):
        self.url = url

    def _run(self, work):
        # one short transaction per call; add a pool when load requires it
        try:
            with psycopg.connect(self.url, row_factory=dict_row, connect_timeout=5) as connection:
                return work(connection)
        except psycopg.Error as error:
            raise StorageError(str(error)) from error

    def create_tables(self) -> None:
        self._run(lambda c: c.execute(SCHEMA.read_text(encoding="utf-8")))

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
               RETURNING password_hash, role, totp_secret, totp_enabled""",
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
               RETURNING u.username, u.role, u.totp_enabled""",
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
            "UPDATE users SET password_hash = %s WHERE username = %s", (password_hash, username)))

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

    def add_user(self, username: str, password_hash: str, role: str) -> bool:
        """False if the name is taken."""
        def work(c):
            added = c.execute(
                """INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s)
                   ON CONFLICT (username) DO NOTHING RETURNING username""",
                (username, password_hash, role)).fetchone()
            if added:
                c.execute("INSERT INTO auth_events (username, event) VALUES (%s, 'account_created')",
                          (username,))
            return bool(added)

        return self._run(work)

    def change_user(self, username: str, *, password_hash: str | None = None,
                    active: bool | None = None) -> bool:
        """Reset a password, or enable or disable. Ends the user's sessions."""
        def work(c):
            changed = c.execute(
                """UPDATE users SET password_hash = coalesce(%s, password_hash),
                       active = coalesce(%s, active), failed_attempts = 0, locked_until = NULL
                   WHERE username = %s RETURNING username""",
                (password_hash, active, username)).fetchone()
            if changed:
                event = ("password_reset" if password_hash else
                         "account_enabled" if active else "account_disabled")
                c.execute("DELETE FROM sessions WHERE username = %s", (username,))
                c.execute("INSERT INTO auth_events (username, event) VALUES (%s, %s)", (username, event))
            return bool(changed)

        return self._run(work)

    def list_users(self) -> list[dict]:
        return self._run(lambda c: c.execute(
            """SELECT username, role, active, totp_enabled, locked_until > now() AS locked
               FROM users ORDER BY username"""
        ).fetchall())

    def save_assessment(self, actor: str, inputs: dict, result: dict) -> str:
        row = self._run(lambda c: c.execute(
            """INSERT INTO assessments (created_by, application_id, model_version,
                   policy_version, policy_sha256, status, inputs, result)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (actor, inputs["SK_ID_CURR"], result["model_version"], result["policy_version"],
             result["policy_sha256"], result["status"], Jsonb(inputs), Jsonb(result)),
        ).fetchone())
        return str(row["id"])

    def get_assessment(self, assessment_id: UUID) -> dict | None:
        def work(c):
            record = c.execute("SELECT * FROM assessments WHERE id = %s", (assessment_id,)).fetchone()
            if record:
                record["decisions"] = c.execute(
                    """SELECT created_at, decided_by, decision, reason
                       FROM decisions WHERE assessment_id = %s ORDER BY id""",
                    (assessment_id,),
                ).fetchall()
            return record

        return self._run(work)

    def list_assessments(self, limit: int = 50, awaiting: bool = False,
                         application_id: int | None = None) -> list[dict]:
        """Newest first, without the applicant's inputs.

        awaiting: only applications whose latest assessment has no decision yet.
        """
        latest_only = "DISTINCT ON (a.application_id)" if awaiting else ""
        inner_order = "ORDER BY a.application_id, a.created_at DESC" if awaiting else ""
        keep = "WHERE decision IS NULL" if awaiting else ""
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

    def monitoring_records(self, model_version: str, days: int) -> list[dict]:
        """The latest assessment of each application, so retries do not count twice."""
        return self._run(lambda c: c.execute(
            """SELECT DISTINCT ON (a.application_id) a.inputs, a.result,
                      (SELECT d.decision FROM decisions d WHERE d.assessment_id = a.id
                       ORDER BY d.id DESC LIMIT 1) AS decision
               FROM assessments a
               WHERE a.model_version = %s AND a.created_at >= now() - make_interval(days => %s)
               ORDER BY a.application_id, a.created_at DESC""",
            (model_version, days),
        ).fetchall())

    def save_decision(self, assessment_id: UUID, actor: str, decision: str, reason: str) -> dict | None:
        """Returns None if there is no such assessment."""
        return self._run(lambda c: c.execute(
            """INSERT INTO decisions (assessment_id, decided_by, decision, reason)
               SELECT id, %s, %s, %s FROM assessments WHERE id = %s
               RETURNING created_at, decided_by, decision, reason""",
            (actor, decision, reason, assessment_id),
        ).fetchone())
