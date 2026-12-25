"""PostgreSQL audit store."""
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

SCHEMA = Path(__file__).with_name("schema.sql")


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

    def list_assessments(self, limit: int = 50) -> list[dict]:
        """Newest first, without the applicant's inputs."""
        return self._run(lambda c: c.execute(
            """SELECT a.id, a.created_at, a.created_by, a.application_id, a.status,
                      (a.result -> 'model' ->> 'probability_of_default')::float AS probability,
                      (SELECT d.decision FROM decisions d WHERE d.assessment_id = a.id
                       ORDER BY d.id DESC LIMIT 1) AS decision
               FROM assessments a ORDER BY a.created_at DESC LIMIT %s""",
            (limit,),
        ).fetchall())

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
