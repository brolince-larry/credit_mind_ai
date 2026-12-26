"""Every payment received, and M-PESA requests that did not become one."""
from typing import Literal

from fastapi import Depends, FastAPI
from pydantic import BaseModel, ConfigDict, Field

from creditmind.mpesa.service import mask_phone, status

SHOWN = 200


class PaymentSearch(BaseModel):
    """Sent in the body, so references and names stay out of server logs."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    days: int = Field(30, ge=1, le=365)
    method: Literal["all", "mpesa", "staff"] = "all"
    text: str = Field("", max_length=100)


def add_payment_routes(app: FastAPI, may, audit_store) -> None:
    @app.post("/v1/payments/search", dependencies=[Depends(may("view"))])
    def payments(body: PaymentSearch, audit=Depends(audit_store)):
        found = audit.search_payments(body.days, body.method, body.text, SHOWN)
        open_requests = [
            {k: r[k] for k in ("checkout_request_id", "created_at", "loan_id", "amount", "requested_by")}
            | {"phone": mask_phone(r["phone"]), "status": status(r)}
            for r in audit.mpesa_requests_since(body.days)]
        return found | {"requests": [r for r in open_requests if r["status"] != "paid"][:SHOWN]}
