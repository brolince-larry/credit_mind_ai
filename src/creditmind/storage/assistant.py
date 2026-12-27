"""Every question to the assistant and its answer."""
from uuid import UUID

CUSTOMER = "self-service"


class AssistantStore:
    """Mixed into PostgresStore, which provides _run."""

    def open_question(self, asked_by: str, application_id: int | None, assessment_id: UUID | None, question: str,
                      daily_limit: int, customer_ids: list[int] | None = None, customer_limit: int = 0) -> int | None:
        """Save the question before it is asked. None if today's limit is used up."""
        def work(c):
            c.execute("SELECT pg_advisory_xact_lock(hashtextextended('assistant', 0))")
            today = "SELECT count(*) AS n FROM assistant_questions WHERE created_at > now() - interval '1 day'"
            if c.execute(today).fetchone()["n"] >= daily_limit:
                return None
            if customer_ids is not None and c.execute(
                    today + " AND asked_by = %s AND application_id = ANY(%s)",
                    (CUSTOMER, customer_ids)).fetchone()["n"] >= customer_limit:
                return None
            return c.execute(
                """INSERT INTO assistant_questions (asked_by, application_id, assessment_id, question)
                   VALUES (%s, %s, %s, %s) RETURNING id""",
                (asked_by, application_id, assessment_id, question)).fetchone()["id"]

        return self._run(work)

    def save_answer(self, question_id: int, model: str, answer: str) -> None:
        self._run(lambda c: c.execute(
            "INSERT INTO assistant_answers (question_id, model, answer) VALUES (%s, %s, %s)",
            (question_id, model, answer)))

    def latest_letter(self, application_ids: list[int]) -> dict | None:
        """The newest decision letter for these records, unless consent for it was withdrawn."""
        row = self._run(lambda c: c.execute(
            """SELECT n.content FROM notices n JOIN assessments a ON a.id = n.assessment_id
               WHERE a.application_id = ANY(%s) AND NOT EXISTS (
                   SELECT 1 FROM consent_events e WHERE e.application_id = a.application_id
                     AND e.reference = a.consent_reference AND e.event = 'withdrawn')
               ORDER BY n.id DESC LIMIT 1""", (application_ids,)).fetchone())
        return row and row["content"]
