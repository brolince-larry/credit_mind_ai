"""HTTP layer. All lending logic lives in AssessmentService."""
import logging
import os
import secrets
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field

from creditmind.api.schemas import build_application_model
from creditmind.decision.assessment import DEFAULT_MODEL, AssessmentService
from creditmind.storage.postgres import PostgresStore, StorageError

PROJECT_ROOT = Path(__file__).resolve().parents[3]
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
log = logging.getLogger("creditmind")


class Decision(BaseModel):
    """The loan officer's own decision; who made it comes from their key."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision: Literal["approve", "decline", "refer"]
    reason: str = Field(min_length=1, max_length=2000)


def parse_api_keys(users: str | None, single: str | None) -> dict[str, str]:
    """'alice:key1,bob:key2' plus an optional single development key."""
    keys = {}
    for entry in filter(None, (users or "").split(",")):
        name, separator, key = entry.partition(":")
        if not (separator and name.strip() and key.strip()):
            raise ValueError("CREDITMIND_API_KEYS must look like name:key,name:key")
        keys[name.strip()] = key.strip()
    if single:
        keys["local-dev"] = single
    if len(set(keys.values())) != len(keys):
        raise ValueError("Every user needs a different API key.")
    return keys


def create_app(service: AssessmentService, api_keys: dict[str, str], store) -> FastAPI:
    app = FastAPI(title="CreditMind AI", version="0.2.0")
    fields = service.scoring.input_fields()
    Application = build_application_model(fields)

    def current_user(sent: str | None = Depends(api_key_header)) -> str:
        if not api_keys:
            raise HTTPException(503, "Server has no API key configured.")
        for name, key in api_keys.items():
            if sent and secrets.compare_digest(sent.encode(), key.encode()):
                return name
        raise HTTPException(401, "Missing or wrong X-API-Key header.")

    def audit_store():
        if store is None:
            raise HTTPException(503, "No audit database configured (CREDITMIND_DATABASE_URL).")
        return store

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError):
        # name the field, but do not echo applicant data back
        problems = [{"field": ".".join(map(str, e["loc"][1:])), "problem": e["msg"]}
                    for e in error.errors()]
        return JSONResponse({"detail": problems}, status_code=422)

    @app.exception_handler(StorageError)
    async def storage_failed(request: Request, error: StorageError):
        # database messages can contain row data, so only the error type is logged
        log.error("Audit storage failed: %s", type(error.__cause__).__name__)
        return JSONResponse({"detail": "Audit database unavailable; nothing was returned."},
                            status_code=503)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/v1/fields", dependencies=[Depends(current_user)])
    def list_fields():
        return {name: "number" if kind is float else "text" for name, kind in fields.items()}

    @app.post("/v1/assessments")
    def assess(application: Application, user: str = Depends(current_user),
               audit=Depends(audit_store)):
        inputs = application.model_dump()
        result = service.assess(inputs)
        # saved first: a result that cannot be recorded is not handed out
        assessment_id = audit.save_assessment(user, inputs, result)
        return {"assessment_id": assessment_id} | result

    @app.get("/v1/assessments", dependencies=[Depends(current_user)])
    def recent_assessments(limit: int = Query(50, ge=1, le=200), audit=Depends(audit_store)):
        return audit.list_assessments(limit)

    @app.get("/v1/assessments/{assessment_id}", dependencies=[Depends(current_user)])
    def read_assessment(assessment_id: UUID, audit=Depends(audit_store)):
        record = audit.get_assessment(assessment_id)
        if record is None:
            raise HTTPException(404, "No such assessment.")
        return record

    @app.post("/v1/assessments/{assessment_id}/decisions", status_code=201)
    def decide(assessment_id: UUID, body: Decision, user: str = Depends(current_user),
               audit=Depends(audit_store)):
        saved = audit.save_decision(assessment_id, user, body.decision, body.reason)
        if saved is None:
            raise HTTPException(404, "No such assessment.")
        return saved

    return app


def create_default_app() -> FastAPI:
    """Used by uvicorn; reads its settings from the environment."""
    bundle = os.environ.get("CREDITMIND_MODEL_DIR", DEFAULT_MODEL)
    policy = os.environ.get("CREDITMIND_POLICY", PROJECT_ROOT / "config" / "lending_policy.toml")
    database = os.environ.get("CREDITMIND_DATABASE_URL")
    keys = parse_api_keys(os.environ.get("CREDITMIND_API_KEYS"), os.environ.get("CREDITMIND_API_KEY"))
    service = AssessmentService.load(Path(bundle), Path(policy))
    return create_app(service, keys, PostgresStore(database) if database else None)
