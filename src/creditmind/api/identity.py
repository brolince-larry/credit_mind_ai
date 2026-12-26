"""Recording that a customer's ID was checked."""
import hashlib
import hmac
import re
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Path
from pydantic import BaseModel, ConfigDict, Field


class IdentityCheck(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    outcome: Literal["verified", "rejected"]
    document: Literal["national_id", "passport"]
    number: str = Field(min_length=5, max_length=20)
    seen_in_person: bool = False
    note: str = Field("", max_length=500)


def add_identity_routes(app: FastAPI, may, audit_store, id_key: str | None) -> None:
    @app.post("/v1/customers/{application_id}/identity", status_code=201)
    def record(body: IdentityCheck, application_id: int = Path(ge=0, le=2**62), user=Depends(may("assess")),
               audit=Depends(audit_store)):
        if not id_key:
            raise HTTPException(503, "ID checks are not set up: set CREDITMIND_ID_KEY.")
        number = re.sub(r"[\s-]", "", body.number).upper()
        if not (number.isascii() and number.isalnum() and len(number) >= 5):
            raise HTTPException(400, "That does not look like an ID or passport number.")
        if body.outcome == "verified" and not body.seen_in_person:
            raise HTTPException(400, "Confirm you saw the original document with the person.")
        if body.outcome == "rejected" and not body.note:
            raise HTTPException(400, "Say why the check failed.")
        digest = hmac.new(id_key.encode(), f"{body.document}:{number}".encode(), hashlib.sha256).hexdigest()
        if not audit.save_identity_check(application_id, user.name, body.outcome, body.document, digest,
                                         number[-4:], body.note):
            raise HTTPException(409, "Record the customer's name and phone first.")
        return {"status": audit.identity_status(application_id)}
