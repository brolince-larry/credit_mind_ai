"""Products, offers, loans and repayments."""
from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from creditmind.auth.roles import permissions_of
from creditmind.lending import book, collections
from creditmind.lending.products import Catalogue, affordability, quote
from creditmind.mpesa.service import mask_phone

MONEY = 10**12  # cents; a sanity bound


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class QuoteRequest(Request):
    product_id: str = Field(max_length=40)
    amount: int = Field(gt=0, le=MONEY)  # cents, like all money here
    months: int = Field(ge=1, le=120)
    frequency: Literal["daily", "weekly", "monthly"]


class OfferRequest(QuoteRequest):
    monthly_income: int = Field(ge=0, le=MONEY)
    monthly_expenses: int = Field(ge=0, le=MONEY)
    monthly_obligations: int = Field(ge=0, le=MONEY)


class Acceptance(Request):
    agreement_reference: str = Field(min_length=1, max_length=100)  # the signed agreement
    disbursement_reference: str = Field(min_length=1, max_length=100)  # proof the money or goods left


class Payment(Request):
    amount: int = Field(gt=0, le=MONEY)
    reference: str = Field(min_length=3, max_length=100)  # e.g. the mobile-money transaction code


class Reversal(Request):
    reason: str = Field(min_length=3, max_length=500)


class Note(Request):
    kind: Literal["contact", "promise", "dispute"]
    note: str = Field(min_length=1, max_length=2000)
    promised_on: date | None = None
    promised_amount: int | None = Field(None, gt=0, le=MONEY)


def add_lending_routes(app: FastAPI, catalogue: Catalogue, may, audit_store, require_id: bool = False) -> None:
    signed_in = [Depends(may("view"))]
    officer, finance = may("assess"), may("disburse")
    cashier, collector = may("payments"), may("collect")

    def priced(body: QuoteRequest, start: date) -> dict:
        product = catalogue.products.get(body.product_id)
        if product is None:
            raise HTTPException(404, "No such loan product.")
        try:
            return quote(product, body.amount, body.months, body.frequency, start)
        except ValueError as error:
            raise HTTPException(400, str(error))

    def found(value, what: str):
        if value is None:
            raise HTTPException(404, f"No such {what}.")
        return value

    @app.get("/v1/products", dependencies=signed_in)
    def products():
        return catalogue.describe()

    @app.post("/v1/quotes", dependencies=signed_in)
    def calculate(body: QuoteRequest):
        return priced(body, date.today())  # nothing is saved

    @app.post("/v1/assessments/{assessment_id}/offers", status_code=201)
    def make_offer(assessment_id: UUID, body: OfferRequest, user=Depends(officer), audit=Depends(audit_store)):
        terms = priced(body, date.today())
        check = affordability(terms["instalment"], body.frequency, body.monthly_income, body.monthly_expenses,
                              body.monthly_obligations, catalogue.max_share_of_disposable)
        if not check["affordable"]:
            raise HTTPException(409, f"Not affordable: {check['monthly_instalment'] / 100:,.0f} a month against a "
                                     f"limit of {check['limit'] / 100:,.0f}. Lower the amount or lengthen the term.")
        terms.pop("schedule")  # dated from the day of disbursement, not the day of the offer
        terms |= {"catalogue_version": catalogue.version, "catalogue_sha256": catalogue.sha256,
                  "currency": catalogue.currency, "example": catalogue.example}
        return found(audit.save_offer(assessment_id, user.name, terms, check, catalogue.offer_valid_days),
                     "assessment")

    @app.post("/v1/offers/{offer_id}/accept", status_code=201)
    def accept(offer_id: UUID, body: Acceptance, user=Depends(finance), audit=Depends(audit_store)):
        offer = found(audit.get_offer(offer_id), "offer")
        terms = offer["terms"]
        if terms["catalogue_sha256"] != catalogue.sha256:
            raise HTTPException(409, "Loan products changed since this offer. Make a new one.")
        if require_id and audit.identity_status(offer["application_id"]) != "verified":
            raise HTTPException(409, "Verify the customer's ID before disbursing.")
        today = date.today()
        schedule = priced(QuoteRequest(**{k: terms[k] for k in QuoteRequest.model_fields}), today)["schedule"]
        return {"loan_id": audit.disburse(offer_id, user.name, body.agreement_reference,
                                          body.disbursement_reference, schedule, today)}

    @app.get("/v1/offers", dependencies=signed_in)
    def waiting(audit=Depends(audit_store)):
        return audit.pending_offers()

    @app.get("/v1/collections")
    def collections_queue(user=Depends(may("view")), audit=Depends(audit_store)):
        result = collections.queue(audit.loans_in_arrears(), date.today())
        if "collect" not in permissions_of(user.role):  # only those who make the calls see whole numbers
            for item in result["items"]:
                item["phone"] = item["phone"] and mask_phone(item["phone"])
        return result

    @app.get("/v1/loans", dependencies=signed_in)
    def loans(arrears: bool = False, audit=Depends(audit_store)):
        everything = audit.list_loans()
        shown = [x for x in everything if not arrears or x["status"] == "in_arrears"]
        for loan in shown:
            loan.pop("schedule", None)
        return {"portfolio": book.portfolio(everything), "ledger": audit.trial_balance(), "loans": shown[:200]}

    @app.get("/v1/loans/{loan_id}", dependencies=signed_in)
    def one_loan(loan_id: UUID, audit=Depends(audit_store)):
        return found(audit.get_loan(loan_id), "loan")

    @app.post("/v1/loans/{loan_id}/payments", status_code=201)
    def pay(loan_id: UUID, body: Payment, user=Depends(cashier), audit=Depends(audit_store)):
        if body.reference.startswith("REVERSAL:"):
            raise HTTPException(400, "That reference is reserved.")
        return found(audit.add_payment(loan_id, user.name, body.amount, body.reference), "loan")

    @app.post("/v1/payments/{payment_id}/reversals", status_code=201)
    def reverse(payment_id: UUID, body: Reversal, user=Depends(cashier), audit=Depends(audit_store)):
        return found(audit.reverse_payment(payment_id, user.name, body.reason), "payment")

    @app.post("/v1/loans/{loan_id}/notes", status_code=201)
    def note(loan_id: UUID, body: Note, user=Depends(collector), audit=Depends(audit_store)):
        promise = body.kind == "promise"
        if promise and (body.promised_on is None or body.promised_amount is None):
            raise HTTPException(400, "A promise to pay needs a date and an amount.")
        if promise and body.promised_on < date.today():
            raise HTTPException(400, "The promised date has already passed.")
        if not audit.add_loan_note(loan_id, user.name, body.kind, body.note, body.promised_on if promise else None,
                                   body.promised_amount if promise else None):
            raise HTTPException(404, "No such loan.")
        return {"recorded": True}
