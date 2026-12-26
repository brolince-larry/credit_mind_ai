"""Finding a customer and seeing everything about them."""
from fastapi import Depends, FastAPI, HTTPException, Path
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


def add_customer_routes(app: FastAPI, may, audit_store) -> None:
    viewer, officer = may("view"), may("assess")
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
    def record(body: Details, application_id: int = number, user=Depends(officer), audit=Depends(audit_store)):
        try:
            phone = normalise_phone(body.phone)
        except ValueError as error:
            raise HTTPException(400, str(error))
        if not audit.save_customer(application_id, user.name, body.full_name, phone):
            raise HTTPException(404, "No such customer.")
        return {"recorded": True}
