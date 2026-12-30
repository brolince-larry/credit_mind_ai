"""Warning flags, and what a reviewer concluded about each."""
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    verdict: Literal["confirmed", "dismissed"]
    note: str = Field(min_length=3, max_length=1000)


def add_fraud_routes(app: FastAPI, may, audit_store) -> None:
    reviewer = may("fraud")

    @app.get("/v1/fraud")
    def flags(user=Depends(reviewer), audit=Depends(audit_store)):
        return [flag | {"own": user.name in flag["staff"]} for flag in audit.fraud_flags()]

    @app.post("/v1/fraud/{key}/review", status_code=201)
    def review(key: str, body: Verdict, user=Depends(reviewer), audit=Depends(audit_store)):
        flag = next((f for f in audit.fraud_flags() if f["key"] == key), None)
        if flag is None:
            raise HTTPException(404, "That flag no longer applies.")
        if user.name in flag["staff"]:
            raise HTTPException(409, "This flag involves your own work. Someone else must review it.")
        audit.save_fraud_review(flag, user.name, body.verdict, body.note)
        return {"recorded": body.verdict}
