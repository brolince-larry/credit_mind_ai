"""The customer's own app: their offers and loans, and paying by M-PESA.

Separate from staff sign-in: a different cookie, limited to these addresses.
"""
import secrets
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.security import APIKeyCookie
from pydantic import BaseModel, ConfigDict, Field

from creditmind.api.assistant import CUSTOMER_DAILY_LIMIT, Question, answer, switched_on
from creditmind.api.mpesa import simulate_payment
from creditmind.assistant import facts
from creditmind.lending import reports
from creditmind.mpesa import service
from creditmind.mpesa.gateway import GatewayError
from creditmind.storage.portal import SESSION_MINUTES

COOKIE = "creditmind_customer"
ASKED_BY = "self-service"


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Phone(Body):
    phone: str = Field(min_length=9, max_length=20)


class SignIn(Phone):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d+$")


class Amount(Body):
    amount: int = Field(gt=0, le=10**12, multiple_of=100)  # cents; M-PESA takes whole shillings


class Pays(Body):
    pays: bool


def add_portal_routes(app: FastAPI, sms, mpesa, catalogue, audit_store, browser_header, limit,
                      cookie_secure: bool, assistant=None, daily_limit: int = 0) -> None:
    session_cookie = APIKeyCookie(name=COOKIE, auto_error=False)
    writes = [Depends(browser_header)]

    def enabled():
        if sms is None:
            raise HTTPException(503, "The customer app is switched off (CREDITMIND_SMS).")

    def number(text: str) -> str:
        try:
            return service.normalise_phone(text)
        except ValueError as error:
            raise HTTPException(400, str(error))

    def one_person(audit, phone: str) -> list[dict]:
        """The customer records for a phone, or none if the phone is recorded under different names."""
        found = audit.customers_with_phone(phone)
        return found if len({" ".join(x["full_name"].lower().split()) for x in found}) == 1 else []

    def customer(token: str | None = Depends(session_cookie), audit=Depends(audit_store)) -> dict:
        enabled()
        phone = token and audit.customer_phone(token)
        records = one_person(audit, phone) if phone else []
        if not records:
            raise HTTPException(401, "Sign in.")
        ids = [x["application_id"] for x in records]
        return {"phone": phone, "name": records[0]["full_name"], "ids": ids, "loans": audit.loans_of(ids)}

    def own_loan(audit, who: dict, loan_id: UUID) -> dict:
        if loan_id not in who["loans"]:
            raise HTTPException(404, "No such loan.")  # the same answer as for a loan that does not exist
        return audit.get_loan(loan_id)

    def own_request(audit, who: dict, checkout_id: str) -> dict:
        found = audit.mpesa_request(checkout_id)
        if found is None or found["loan_id"] not in who["loans"]:
            raise HTTPException(404, "No such request.")
        return found

    def offers(audit, who: dict) -> list[dict]:
        return [{"id": x["id"], "expires_on": x["expires_on"], "accepted": x["accepted_at"] is not None,
                 **{k: x["terms"][k] for k in ("product_name", "principal", "deposit", "instalment", "frequency",
                                               "months", "total_repayable", "interest", "fee")}}
                for x in audit.pending_offers() if x["application_id"] in who["ids"]]

    def connected():
        if mpesa is None:
            raise HTTPException(503, "Paying by M-PESA is not available.")
        return mpesa

    @app.post("/v1/portal/code", status_code=202, dependencies=writes + [Depends(limit), Depends(enabled)])
    def send_code(body: Phone, audit=Depends(audit_store)):
        phone = number(body.phone)
        code = f"{secrets.randbelow(10**6):06d}"
        if one_person(audit, phone) and audit.save_code(phone, code):
            sms.send(phone, f"Your CreditMind code is {code}. It works for 5 minutes. Never share it.")
        return {"sent": True}  # the same answer whether or not the phone is known

    @app.post("/v1/portal/session", dependencies=writes + [Depends(limit), Depends(enabled)])
    def sign_in(body: SignIn, response: Response, audit=Depends(audit_store)):
        phone = number(body.phone)
        if not (one_person(audit, phone) and audit.use_code(phone, body.code)):
            raise HTTPException(401, "That code is wrong or has expired.")
        audit.confirm_phone(phone, sms.simulated)
        response.set_cookie(COOKIE, audit.start_customer_session(phone), max_age=SESSION_MINUTES * 60,
                            path="/v1/portal", httponly=True, secure=cookie_secure, samesite="strict")
        return {"signed_in": True}

    @app.delete("/v1/portal/session", status_code=204, dependencies=writes)
    def sign_out(request: Request, audit=Depends(audit_store)):
        if token := request.cookies.get(COOKIE):
            audit.end_customer_session(token)
        response = Response(status_code=204)
        response.delete_cookie(COOKIE, path="/v1/portal")
        return response

    @app.get("/v1/portal/me")
    def me(who=Depends(customer), audit=Depends(audit_store)):
        loans = []
        for loan_id in who["loans"]:
            loan = audit.get_loan(loan_id)
            loans.append({"id": loan_id, "product_name": loan["terms"]["product_name"],
                          "total": loan["paid"] + loan["balance"],
                          **{k: loan[k] for k in ("paid", "balance", "arrears", "next_due", "status")}})
        # verified if any of this person's customer records is
        verified = any(audit.identity_status(x) == "verified" for x in who["ids"])
        return {"name": who["name"], "phone": service.mask_phone(who["phone"]), "loans": loans, "verified": verified,
                "assistant": assistant.mode if assistant else "off",
                "offers": offers(audit, who), "products": catalogue.describe(),
                "mpesa": {"enabled": mpesa is not None, "simulated": bool(mpesa and mpesa.simulated)}}

    @app.post("/v1/portal/ask", dependencies=writes)
    def ask(body: Question, who=Depends(customer), audit=Depends(audit_store)):
        switched_on(assistant)
        sheet = facts.customer_facts(audit.latest_letter(who["ids"]), [audit.get_loan(x) for x in who["loans"]],
                                     any(audit.identity_status(x) == "verified" for x in who["ids"]))
        return answer(audit, assistant, facts.CUSTOMER, sheet, body.question, asked_by=ASKED_BY,
                      application_id=who["ids"][0], assessment_id=None, daily_limit=daily_limit,
                      customer_ids=who["ids"], customer_limit=CUSTOMER_DAILY_LIMIT)

    @app.get("/v1/portal/loans/{loan_id}")
    def one_loan(loan_id: UUID, who=Depends(customer), audit=Depends(audit_store)):
        loan = own_loan(audit, who, loan_id)
        statement = reports.statement(loan)
        for line in statement["payments"]:  # staff's reasons and internal references stay inside
            line.pop("reason")
            if line["reversal"]:
                line["reference"] = "Reversal"
        newest = loan["mpesa"][0] if loan["mpesa"] else None  # an older failure is no longer news
        waiting = newest if newest and newest["status"] != "paid" else None
        return statement | {"next_due": loan["next_due"], "request": waiting and {
            k: waiting[k] for k in ("checkout_request_id", "amount", "status", "created_at")}}

    @app.post("/v1/portal/loans/{loan_id}/pay", status_code=201, dependencies=writes)
    def pay(loan_id: UUID, body: Amount, who=Depends(customer), audit=Depends(audit_store),
            gateway=Depends(connected)):
        own_loan(audit, who, loan_id)
        audit.open_for_request(loan_id, body.amount)
        try:  # only ever to the phone that signed in
            merchant_id, checkout_id = gateway.stk_push(who["phone"], body.amount // 100, str(loan_id))
        except GatewayError:
            raise HTTPException(502, "M-PESA did not accept the request. Try again later.")
        audit.save_mpesa_request(loan_id, ASKED_BY, service.mask_phone(who["phone"]), body.amount, merchant_id,
                                 checkout_id)
        return {"checkout_request_id": checkout_id}

    @app.post("/v1/portal/mpesa/{checkout_id}/check", dependencies=writes)
    def check(checkout_id: str, who=Depends(customer), audit=Depends(audit_store), gateway=Depends(connected)):
        own_request(audit, who, checkout_id)
        return {"status": service.settle(audit, gateway, checkout_id)}

    @app.post("/v1/portal/mpesa/{checkout_id}/simulate", dependencies=writes)
    def simulate(checkout_id: str, body: Pays, who=Depends(customer), audit=Depends(audit_store),
                 gateway=Depends(connected)):
        if not gateway.simulated:
            raise HTTPException(404, "Only the simulator can do this.")
        found = own_request(audit, who, checkout_id)
        return {"status": simulate_payment(audit, gateway, found, body.pays)}

    @app.post("/v1/portal/offers/{offer_id}/accept", dependencies=writes)
    def accept(offer_id: UUID, who=Depends(customer), audit=Depends(audit_store)):
        if offer_id not in [x["id"] for x in offers(audit, who)]:
            raise HTTPException(404, "That offer is no longer open.")
        audit.accept_offer(offer_id)
        return {"accepted": True}
