"""Ask about a decision. Questions are limited per day and kept with their answers."""
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from creditmind.assistant import facts
from creditmind.assistant.providers import AssistantError

DAILY_LIMIT = 200           # all questions together
CUSTOMER_DAILY_LIMIT = 10   # one customer


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=3, max_length=500)


def switched_on(assistant):
    if assistant is None:
        raise HTTPException(503, "The assistant is switched off (CREDITMIND_ASSISTANT).")
    return assistant


def answer(audit, assistant, instructions: str, sheet: str, question: str, **who) -> dict:
    asked = audit.open_question(question=question, **who)
    if asked is None:
        raise HTTPException(429, "Today's limit for questions is used up. Try again tomorrow.")
    try:
        text, model = assistant.answer(instructions, sheet, question)
    except AssistantError as error:
        raise HTTPException(502, str(error))
    audit.save_answer(asked, model, text)
    return {"answer": text, "mode": assistant.mode}


def add_assistant_routes(app: FastAPI, assistant, daily_limit: int, may, audit_store) -> None:
    @app.get("/v1/assistant", dependencies=[Depends(may("view"))])
    def state():
        return {"mode": assistant.mode if assistant else "off"}

    @app.post("/v1/assessments/{assessment_id}/ask")
    def ask(assessment_id: UUID, body: Question, user=Depends(may("view")), audit=Depends(audit_store)):
        switched_on(assistant)
        record = audit.get_assessment(assessment_id)
        if record is None:
            raise HTTPException(404, "No such assessment.")
        if record["consent_withdrawn"]:
            raise HTTPException(409, "The applicant withdrew consent. Their data is not used further.")
        return answer(audit, assistant, facts.STAFF, facts.staff_facts(record), body.question,
                      asked_by=user.name, application_id=record["application_id"], assessment_id=assessment_id,
                      daily_limit=daily_limit)
