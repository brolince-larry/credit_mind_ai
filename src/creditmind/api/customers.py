"""Finding a customer and seeing everything about them."""
from fastapi import Depends, FastAPI, HTTPException, Path, Response
from pydantic import BaseModel, ConfigDict, Field

from creditmind.mpesa.service import normalise_phone


class Search(BaseModel):
    """Sent in the body, so names and phone numbers stay out of server logs."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field("", max_length=100)


class Details(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    full_name: str = Field(min_length=2, max_length=100)
    phone: str = Field(min_length=9, max_length=20)


class PhoneAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approve: bool


def add_customer_routes(app: FastAPI, may, audit_store) -> None:
    viewer, officer, approver = may("view"), may("assess"), may("approve_phone")
    number = Path(ge=0, le=2**62)

    @app.post("/v1/customers/search", dependencies=[Depends(viewer)])
    def search(body: Search, audit=Depends(audit_store)):
        return audit.search_customers(body.text)

    @app.get("/v1/customers/{application_id}", dependencies=[Depends(viewer)])
    def one(application_id: int = number, audit=Depends(audit_store)):
        customer = audit.get_customer(application_id)
        if customer is None:
            raise HTTPException(404, "No such customer.")
        return customer

    @app.post("/v1/customers/{application_id}/details", status_code=201)
    def record(body: Details, response: Response, application_id: int = number, user=Depends(officer),
               audit=Depends(audit_store)):
        try:
            phone = normalise_phone(body.phone)
        except ValueError as error:
            raise HTTPException(400, str(error))
        saved = audit.save_customer(application_id, user.name, body.full_name, phone)
        if not saved:
            raise HTTPException(404, "No such customer.")
        if saved == "pending":
            response.status_code = 202  # accepted, not done
        return {"recorded": saved == "saved"}

    @app.get("/v1/phone-changes", dependencies=[Depends(approver)])
    def waiting(audit=Depends(audit_store)):
        return audit.pending_phone_changes()

    @app.post("/v1/phone-changes/{request_id}/answer")
    def answer(body: PhoneAnswer, request_id: int = Path(ge=1, le=2**62), user=Depends(approver),
               audit=Depends(audit_store)):
        if not audit.answer_phone_change(request_id, user.name, body.approve):
            raise HTTPException(404, "That request is no longer waiting.")
        return {"approved": body.approve}
