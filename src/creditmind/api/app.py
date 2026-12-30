"""HTTP layer. All lending logic lives in AssessmentService."""
import base64
import io
import json
import logging
import os
import secrets
from pathlib import Path
from typing import Literal
from uuid import UUID

import segno
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyCookie, APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field

from creditmind.api.assistant import DAILY_LIMIT, add_assistant_routes
from creditmind.api.csv_export import as_csv
from creditmind.api.customers import add_customer_routes
from creditmind.api.dashboard import add_dashboard_routes
from creditmind.api.fraud import add_fraud_routes
from creditmind.api.governance import add_governance_routes
from creditmind.api.identity import add_identity_routes
from creditmind.api.lending import add_lending_routes
from creditmind.api.limits import RateLimiter
from creditmind.api.mpesa import add_mpesa_routes
from creditmind.api.payments import add_payment_routes
from creditmind.api.portal import add_portal_routes
from creditmind.api.reports import add_report_routes
from creditmind.api.schemas import build_application_model
from creditmind.api.staff import add_staff_routes
from creditmind.assistant.providers import load_assistant
from creditmind.auth.roles import OFFICER, PERMISSIONS, ROLES, permissions_of
from creditmind.auth.service import SESSION_HOURS, AuthService, CodeRequired, User
from creditmind.auth.totp import setup_uri
from creditmind.decision.assessment import DEFAULT_MODEL, AssessmentService, model_version
from creditmind.decision.notice import build_notice, load_settings
from creditmind.lending.products import Catalogue
from creditmind.monitoring import drift, outcomes
from creditmind.mpesa.gateway import load_gateway
from creditmind.ops.logs import add_request_logging
from creditmind.ops.logs import configure as configure_logging
from creditmind.portal.sms import load_sms
from creditmind.storage.postgres import PostgresStore, Refused, StorageError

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
    code: str | None = Field(None, max_length=20)  # two-step sign-in


class Password(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1, max_length=200)


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class Code(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=6, max_length=10)


class Outcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["repaid", "late", "defaulted"]


def load_reference(bundle: Path, name: str = "monitoring_reference.json") -> dict | None:
    """A report built from the test data, if it was built for exactly this model."""
    path = Path(bundle) / name
    if not path.is_file():
        return None
    reference = json.loads(path.read_text(encoding="utf-8"))
    return reference if reference["model_version"] == model_version(bundle) else None


REGISTER_COLUMNS = ["application_id", "assessed_at", "assessed_by", "model_version", "policy_version",
                    "status", "probability", "decision", "decided_by", "decided_at"]


def qr_image(text: str) -> str:
    buffer = io.BytesIO()
    # black on white in every theme, so phones can read it
    segno.make(text).save(buffer, kind="svg", scale=5, dark="#000", light="#fff")
    return "data:image/svg+xml;base64," + base64.b64encode(buffer.getvalue()).decode()


class Withdrawal(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    application_id: int = Field(ge=0, le=2**62)
    reference: str = Field(min_length=1, max_length=100)


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    statement: str = Field(min_length=1, max_length=2000)  # what the applicant says


class NoticeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    explanation: str = Field(min_length=20, max_length=2000)  # written for the applicant


def parse_api_keys(users: str | None, single: str | None) -> dict[str, str]:
    """'alice:key1,ledger@finance:key2' plus an optional single development key.

    A name without '@role' is a loan officer.
    """
    keys = {}
    for entry in filter(None, (users or "").split(",")):
        name, separator, key = entry.partition(":")
        if not (separator and name.strip() and key.strip()):
            raise ValueError("CREDITMIND_API_KEYS must look like name:key,name@role:key")
        if "@" in name and name.strip().partition("@")[2] not in ROLES:
            raise ValueError(f"Unknown role in CREDITMIND_API_KEYS; use one of {', '.join(ROLES)}.")
        keys[name.strip()] = key.strip()
    if single:
        keys["local-dev"] = single
    if len(set(keys.values())) != len(keys):
        raise ValueError("Every user needs a different API key.")
    return keys


def create_app(service: AssessmentService, api_keys: dict[str, str], store, auth: AuthService | None = None,
               cookie_secure: bool = True, docs: bool = True, notice_settings: dict | None = None,
               reference: dict | None = None, catalogue: Catalogue | None = None, mpesa=None,
               fairness: dict | None = None, sms=None, id_key: str | None = None,
               require_id: bool = False, assistant=None, assistant_daily: int = DAILY_LIMIT,
               require_two_step: bool = False) -> FastAPI:
    app = FastAPI(title="CreditMind AI", version="0.5.0", docs_url="/docs" if docs else None,
                  redoc_url=None, openapi_url="/openapi.json" if docs else None)
    # per client address: password checks are expensive and are what gets attacked
    password_limit = RateLimiter(10, 60)
    request_limit = RateLimiter(300, 60)

    def too_many(seconds: int) -> JSONResponse:
        return JSONResponse({"detail": f"Too many requests. Try again in {seconds} seconds."},
                            status_code=429, headers={"Retry-After": str(seconds)})

    def client_of(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def limit_password_checks(request: Request):
        seconds = password_limit.retry_after(client_of(request))
        if seconds:
            raise HTTPException(429, f"Too many attempts. Try again in {seconds} seconds.",
                                headers={"Retry-After": str(seconds)})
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
                    name, _, role = name.partition("@")
                    return User(name, role or OFFICER)
        elif auth and (user := auth.user_for(token)):  # people, in a browser
            require_browser_header(request)
            own = ("/v1/session", "/v1/account/password")  # open however unfinished the account is
            if user.must_change and request.url.path not in own:
                raise HTTPException(403, "Choose your own password first.")
            setup = ("/v1/account/two-step/setup", "/v1/account/two-step/enable")
            if require_two_step and not user.two_step and request.url.path not in own + setup:
                raise HTTPException(403, "Set up two-step sign-in first.")
            return user
        raise HTTPException(401, "Sign in, or send a valid X-API-Key header.")

    def may(permission: str):
        def check(user: User = Depends(current_user)) -> User:
            if user.role not in PERMISSIONS[permission]:
                raise HTTPException(403, "Your role does not allow this.")
            return user
        return check

    officer, viewer, administrator = may("assess"), may("view"), may("staff")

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

    notice_settings = notice_settings or load_settings(PROJECT_ROOT / "config" / "notice.toml")

    @app.exception_handler(Refused)
    async def refused(request: Request, error: Refused):
        return JSONResponse({"detail": str(error)}, status_code=409)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    # /health says the process is up; /ready says it can do its job
    @app.get("/ready")
    def ready(audit=Depends(audit_store)):
        if not audit.schema_is_current():
            raise HTTPException(503, "The database needs migrating (scripts/init_database.py).")
        return {"status": "ready"}

    @app.middleware("http")
    async def limit_and_do_not_cache(request: Request, call_next):
        seconds = (request_limit.retry_after(client_of(request))
                   if request.url.path.startswith("/v1/") else 0)
        response = too_many(seconds) if seconds else await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/v1/session",
              dependencies=[Depends(require_browser_header), Depends(limit_password_checks)])
    def sign_in(body: Credentials, response: Response, service: AuthService = Depends(accounts)):
        try:
            signed_in = service.sign_in(body.username, body.password, body.code)
        except CodeRequired:
            return JSONResponse({"detail": "Enter the code from your authenticator app.",
                                 "code_required": True}, status_code=401)
        if signed_in is None:
            raise HTTPException(401, "Wrong name, password or code, or the account is locked or disabled.")
        token, user = signed_in
        response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_HOURS * 3600, path="/",
                            httponly=True, secure=cookie_secure, samesite="strict")
        return describe(user)

    def describe(user: User) -> dict:
        return {"username": user.name, "role": user.role, "two_step": user.two_step,
                "two_step_required": require_two_step,
                "must_change_password": user.must_change, "permissions": permissions_of(user.role)}

    @app.get("/v1/session")
    def who_am_i(user: User = Depends(current_user)):
        return describe(user)

    @app.delete("/v1/session", status_code=204, dependencies=[Depends(require_browser_header)])
    def sign_out(token: str | None = Depends(session_cookie), service: AuthService = Depends(accounts)):
        service.sign_out(token)
        response = Response(status_code=204)
        response.delete_cookie(SESSION_COOKIE, path="/")
        return response

    def own_account(user: User = Depends(current_user), token: str | None = Depends(session_cookie),
                    sent: str | None = Depends(api_key_header)) -> tuple[User, str]:
        if sent or not token:
            raise HTTPException(403, "Sign in with your account to change it.")
        return user, token

    wrong_password = "That password is not right, or the account is now locked."
    guarded = [Depends(limit_password_checks)]

    @app.post("/v1/account/password", status_code=204, dependencies=guarded)
    def change_password(body: PasswordChange, who=Depends(own_account),
                        service: AuthService = Depends(accounts)):
        try:
            changed = service.change_password(*who, body.current_password, body.new_password)
        except ValueError as error:
            raise HTTPException(400, str(error))
        if not changed:
            raise HTTPException(400, wrong_password)
        return Response(status_code=204)

    @app.post("/v1/account/two-step/setup", dependencies=guarded)
    def set_up_two_step(body: Password, who=Depends(own_account), service: AuthService = Depends(accounts)):
        user, _ = who
        try:
            secret = service.start_two_step(user, body.password)
        except ValueError as error:
            raise HTTPException(400, str(error))
        if secret is None:
            raise HTTPException(400, wrong_password)
        return {"secret": secret, "qr": qr_image(setup_uri(secret, user.name))}

    @app.post("/v1/account/two-step/enable", dependencies=guarded)
    def enable_two_step(body: Code, who=Depends(own_account), service: AuthService = Depends(accounts)):
        codes = service.enable_two_step(*who, body.code)
        if codes is None:
            raise HTTPException(400, "That code is not right. Check the app and your phone's clock.")
        return {"recovery_codes": codes}

    @app.post("/v1/account/two-step/disable", status_code=204, dependencies=guarded)
    def disable_two_step(body: Password, who=Depends(own_account), service: AuthService = Depends(accounts)):
        if require_two_step:
            raise HTTPException(409, "Two-step sign-in is required here, so it stays on.")
        if not service.disable_two_step(*who, body.password):
            raise HTTPException(400, wrong_password)
        return Response(status_code=204)

    @app.get("/v1/fields", dependencies=[Depends(viewer)])
    def list_fields():
        return {name: "number" if kind is float else "text" for name, kind in fields.items()}

    @app.post("/v1/assessments")
    def assess(application: Application, user: User = Depends(officer),
               audit=Depends(audit_store)):
        inputs = application.model_dump()
        consent = inputs.pop("consent_reference").strip()
        result = service.assess(inputs)
        # saved first: a result that cannot be recorded is not handed out
        assessment_id = audit.save_assessment(user.name, inputs, result, consent)
        return {"assessment_id": assessment_id} | result

    @app.get("/v1/assessments", dependencies=[Depends(viewer)])
    def recent_assessments(limit: int = Query(50, ge=1, le=200), awaiting: bool = False,
                           application_id: int | None = Query(None, ge=0, le=2**62),
                           review: bool = False, audit=Depends(audit_store)):
        return audit.list_assessments(limit, awaiting, application_id, review)

    @app.get("/v1/overview", dependencies=[Depends(viewer)])
    def overview(days: int = Query(30, ge=1, le=365), audit=Depends(audit_store)):
        return {"days": days} | audit.overview(days)

    @app.get("/v1/assessments/{assessment_id}", dependencies=[Depends(viewer)])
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

    @app.post("/v1/consents/withdraw", status_code=201)
    def withdraw(body: Withdrawal, user: User = Depends(officer), audit=Depends(audit_store)):
        if not audit.withdraw_consent(body.application_id, body.reference, user.name):
            raise HTTPException(404, "No such consent.")
        return {"withdrawn": True}

    @app.post("/v1/assessments/{assessment_id}/reviews", status_code=201)
    def ask_for_review(assessment_id: UUID, body: ReviewRequest, user: User = Depends(officer),
                       audit=Depends(audit_store)):
        if not audit.request_review(assessment_id, user.name, body.statement):
            raise HTTPException(404, "No such assessment.")
        return {"requested": True}

    @app.post("/v1/assessments/{assessment_id}/notice", status_code=201)
    def issue_notice(assessment_id: UUID, body: NoticeRequest, user: User = Depends(officer),
                     audit=Depends(audit_store)):
        record = audit.get_assessment(assessment_id)
        if record is None:
            raise HTTPException(404, "No such assessment.")
        if not record["decisions"]:
            raise HTTPException(409, "Record a decision before issuing a notice.")
        if record.get("review_open"):
            raise HTTPException(409, "A review is open. Decide it before issuing a notice.")
        notice = build_notice(record, body.explanation, notice_settings)
        audit.save_notice(assessment_id, user.name, notice)  # kept exactly as issued
        return notice

    @app.post("/v1/assessments/{assessment_id}/outcome", status_code=201)
    def record_outcome(assessment_id: UUID, body: Outcome, user: User = Depends(officer),
                       audit=Depends(audit_store)):
        if not audit.save_outcome(assessment_id, user.name, body.outcome):
            raise HTTPException(404, "No such assessment.")
        return {"recorded": body.outcome}

    @app.get("/v1/monitoring", dependencies=[Depends(viewer)])
    def monitoring(days: int = Query(30, ge=1, le=365), audit=Depends(audit_store)):
        report = None
        if reference:
            records = audit.monitoring_records(reference["model_version"], days)
            report = drift.report(reference, records) | {"needed": drift.MIN_RECORDS}
        return {"days": days, "drift": report, "outcomes": outcomes.summarise(audit.outcome_records())}

    @app.get("/v1/register.csv", dependencies=[Depends(viewer)])
    def decision_register(audit=Depends(audit_store)):
        return Response(as_csv(audit.register(), REGISTER_COLUMNS), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="decision-register.csv"'})

    catalogue = catalogue or Catalogue.load(PROJECT_ROOT / "config" / "products.toml")
    add_lending_routes(app, catalogue, may, audit_store, require_id)
    add_identity_routes(app, may, audit_store, id_key)
    add_mpesa_routes(app, mpesa, may, audit_store)
    version = getattr(service, "model_version", "unversioned")
    add_dashboard_routes(app, may, audit_store, version,
                         "off" if mpesa is None else "simulator" if mpesa.simulated else "on", fairness)
    add_governance_routes(app, may, audit_store, version, fairness)
    add_payment_routes(app, may, audit_store)
    add_portal_routes(app, sms, mpesa, catalogue, audit_store, require_browser_header, limit_password_checks,
                      cookie_secure, assistant, assistant_daily)
    add_assistant_routes(app, assistant, assistant_daily, may, audit_store)
    add_customer_routes(app, may, audit_store)
    add_report_routes(app, may, audit_store, notice_settings)

    add_staff_routes(app, may, audit_store)
    add_fraud_routes(app, may, audit_store)

    add_request_logging(app)
    return app


def load_mpesa_settings(path: Path) -> None:
    """Database, M-PESA, SMS, ID-check and assistant lines from .env, for running without containers.

    Real environment variables win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        name, separator, value = line.partition("=")
        if separator and name.startswith(("CREDITMIND_DATABASE_URL", "CREDITMIND_MPESA","CREDITMIND_SMS", "CREDITMIND_ID_KEY", "CREDITMIND_REQUIRE_ID",
                                        "CREDITMIND_REQUIRE_TWO_STEP",
                                        "CREDITMIND_ASSISTANT", "GEMINI_API_KEY")) and value.strip():
            os.environ.setdefault(name.strip(), value.strip())


def create_default_app() -> FastAPI:
    """Used by uvicorn; reads its settings from the environment."""
    configure_logging()
    load_mpesa_settings(PROJECT_ROOT / ".env")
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
        notice_settings=load_settings(os.environ.get("CREDITMIND_NOTICE", PROJECT_ROOT / "config" / "notice.toml")),
        reference=load_reference(Path(bundle)),
        fairness=load_reference(Path(bundle), "fairness.json"),
        catalogue=Catalogue.load(os.environ.get("CREDITMIND_PRODUCTS", PROJECT_ROOT / "config" / "products.toml")),
        mpesa=load_gateway(os.environ),
        sms=load_sms(os.environ),
        assistant=load_assistant(os.environ),
        assistant_daily=int(os.environ.get("CREDITMIND_ASSISTANT_DAILY") or DAILY_LIMIT),
        id_key=os.environ.get("CREDITMIND_ID_KEY"),
        # on unless switched off: money should not leave for someone nobody has identified
        require_id=os.environ.get("CREDITMIND_REQUIRE_ID", "true").lower() != "false",
        # on unless switched off: a stolen password alone must not open customer records
        require_two_step=os.environ.get("CREDITMIND_REQUIRE_TWO_STEP", "true").lower() != "false",
    )
