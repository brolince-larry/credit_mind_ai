"""HTTP layer. All lending logic lives in AssessmentService."""
import logging
import os
import secrets
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyCookie, APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field

from creditmind.api.schemas import build_application_model
from creditmind.auth.service import OFFICER, SESSION_HOURS, AuthService, User
from creditmind.decision.assessment import DEFAULT_MODEL, AssessmentService
from creditmind.storage.postgres import PostgresStore, StorageError

PROJECT_ROOT = Path(__file__).resolve().parents[3]
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
SESSION_COOKIE = "creditmind_session"
session_cookie = APIKeyCookie(name=SESSION_COOKIE, auto_error=False)
# another website cannot make a browser send this header here, which blocks forged requests
BROWSER_HEADER = "X-CreditMind"
log = logging.getLogger("creditmind")


class Decision(BaseModel):
    """The loan officer's own decision; who made it comes from their key."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision: Literal["approve", "decline", "refer"]
    reason: str = Field(min_length=1, max_length=2000)


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=200)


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


def create_app(service: AssessmentService, api_keys: dict[str, str], store, auth: AuthService | None = None,
               cookie_secure: bool = True, docs: bool = True) -> FastAPI:
    app = FastAPI(title="CreditMind AI", version="0.3.0", docs_url="/docs" if docs else None,
                  redoc_url=None, openapi_url="/openapi.json" if docs else None)
    fields = service.scoring.input_fields()
    Application = build_application_model(fields)

    def require_browser_header(request: Request):
        if request.method not in ("GET", "HEAD") and BROWSER_HEADER not in request.headers:
            raise HTTPException(403, f"Missing {BROWSER_HEADER} header.")

    def current_user(request: Request, sent: str | None = Depends(api_key_header),
                     token: str | None = Depends(session_cookie)) -> User:
        if not (api_keys or auth):
            raise HTTPException(503, "Server has no way to sign in configured.")
        if sent:  # scripts and services
            for name, key in api_keys.items():
                if secrets.compare_digest(sent.encode(), key.encode()):
                    return User(name, OFFICER)
        elif auth and (user := auth.user_for(token)):  # people, in a browser
            require_browser_header(request)
            return user
        raise HTTPException(401, "Sign in, or send a valid X-API-Key header.")

    def officer(user: User = Depends(current_user)) -> User:
        if user.role != OFFICER:
            raise HTTPException(403, "Your role can view assessments but not create or decide them.")
        return user

    def accounts() -> AuthService:
        if auth is None:
            raise HTTPException(503, "No account database configured (CREDITMIND_DATABASE_URL).")
        return auth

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

    @app.middleware("http")
    async def no_caching(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/v1/session", dependencies=[Depends(require_browser_header)])
    def sign_in(body: Credentials, response: Response, service: AuthService = Depends(accounts)):
        signed_in = service.sign_in(body.username, body.password)
        if signed_in is None:
            raise HTTPException(401, "Wrong name or password, or the account is locked or disabled.")
        token, user = signed_in
        response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_HOURS * 3600, path="/",
                            httponly=True, secure=cookie_secure, samesite="strict")
        return {"username": user.name, "role": user.role}

    @app.get("/v1/session")
    def who_am_i(user: User = Depends(current_user)):
        return {"username": user.name, "role": user.role}

    @app.delete("/v1/session", status_code=204, dependencies=[Depends(require_browser_header)])
    def sign_out(token: str | None = Depends(session_cookie), service: AuthService = Depends(accounts)):
        service.sign_out(token)
        response = Response(status_code=204)
        response.delete_cookie(SESSION_COOKIE, path="/")
        return response

    @app.get("/v1/fields", dependencies=[Depends(current_user)])
    def list_fields():
        return {name: "number" if kind is float else "text" for name, kind in fields.items()}

    @app.post("/v1/assessments")
    def assess(application: Application, user: User = Depends(officer),
               audit=Depends(audit_store)):
        inputs = application.model_dump()
        result = service.assess(inputs)
        # saved first: a result that cannot be recorded is not handed out
        assessment_id = audit.save_assessment(user.name, inputs, result)
        return {"assessment_id": assessment_id} | result

    @app.get("/v1/assessments", dependencies=[Depends(current_user)])
    def recent_assessments(limit: int = Query(50, ge=1, le=200), awaiting: bool = False,
                           application_id: int | None = Query(None, ge=0, le=2**62),
                           audit=Depends(audit_store)):
        return audit.list_assessments(limit, awaiting, application_id)

    @app.get("/v1/overview", dependencies=[Depends(current_user)])
    def overview(days: int = Query(30, ge=1, le=365), audit=Depends(audit_store)):
        return {"days": days} | audit.overview(days)

    @app.get("/v1/assessments/{assessment_id}", dependencies=[Depends(current_user)])
    def read_assessment(assessment_id: UUID, audit=Depends(audit_store)):
        record = audit.get_assessment(assessment_id)
        if record is None:
            raise HTTPException(404, "No such assessment.")
        return record

    @app.post("/v1/assessments/{assessment_id}/decisions", status_code=201)
    def decide(assessment_id: UUID, body: Decision, user: User = Depends(officer),
               audit=Depends(audit_store)):
        saved = audit.save_decision(assessment_id, user.name, body.decision, body.reason)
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
    store = PostgresStore(database) if database else None
    return create_app(
        service, keys, store, AuthService(store) if store else None,
        cookie_secure=os.environ.get("CREDITMIND_COOKIE_SECURE", "true").lower() != "false",
        docs=os.environ.get("CREDITMIND_DOCS", "on").lower() != "off",
    )
