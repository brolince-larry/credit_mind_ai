"""One JSON object per line, each carrying the ID of the request that caused it.

Never log request bodies, real paths or error messages: they can hold applicant data or secrets.
"""
import json
import logging
import re
import sys
import time
import traceback
import uuid
from contextvars import ContextVar

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

log = logging.getLogger("creditmind")
request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
# an ID sent by a proxy is kept, but only if it cannot smuggle anything into the log
SAFE_ID = re.compile(r"[A-Za-z0-9-]{8,64}")
EXTRA = ("method", "route", "status", "ms", "error", "where")
QUIET = ("/health", "/ready")  # asked every few seconds; logged only when they fail


class JsonLines(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(record.created)),
                "level": record.levelname.lower(), "message": record.getMessage(),
                "request_id": request_id.get()}
        line |= {name: getattr(record, name) for name in EXTRA if hasattr(record, name)}
        return json.dumps({name: value for name, value in line.items() if value is not None})


def configure() -> None:
    """Used by the running server; tests leave logging alone."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLines())
    log.handlers = [handler]
    log.setLevel(logging.INFO)
    log.propagate = False


def where(error: BaseException) -> str:
    """The last line of code the error passed through, without its message."""
    frames = traceback.extract_tb(error.__traceback__)
    return f"{frames[-1].filename}:{frames[-1].lineno}" if frames else "unknown"


def add_request_logging(app: FastAPI) -> None:
    """Add last, so it is the outermost layer and times everything else."""
    @app.middleware("http")
    async def log_request(request: Request, call_next):
        sent = request.headers.get("X-Request-ID", "")
        current = sent if SAFE_ID.fullmatch(sent) else uuid.uuid4().hex
        token = request_id.set(current)
        started = time.perf_counter()
        try:
            try:
                response = await call_next(request)
            except Exception as error:
                log.error("Unhandled error", extra={"error": type(error).__name__, "where": where(error)})
                response = JSONResponse(
                    {"detail": f"Something went wrong. Quote this reference: {current}"}, status_code=500,
                    headers={"Cache-Control": "no-store"})
            route = getattr(request.scope.get("route"), "path", "unmatched")
            if route not in QUIET or response.status_code >= 400:
                log.info("Request", extra={
                    "method": request.method, "route": route, "status": response.status_code,
                    "ms": round((time.perf_counter() - started) * 1000, 1)})
            response.headers["X-Request-ID"] = current
            return response
        finally:
            request_id.reset(token)
