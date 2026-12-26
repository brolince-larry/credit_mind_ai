"""M-PESA: asking a customer to pay, hearing back, and checking the statement."""
import logging
import secrets
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from creditmind.mpesa import service, statement
from creditmind.mpesa.gateway import GatewayError

log = logging.getLogger("creditmind")
ACCEPTED = {"ResultCode": 0, "ResultDesc": "Accepted"}


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Prompt(Request):
    phone: str = Field(min_length=9, max_length=20)
    amount: int = Field(gt=0, le=10**12, multiple_of=100)  # cents; M-PESA takes whole shillings


class Simulation(Request):
    pays: bool


class Statement(Request):
    statement: str = Field(min_length=1, max_length=200_000)  # the CSV file's text


class HideCallbackToken(logging.Filter):
    """The callback address holds a secret, so it must not reach the access log."""

    def filter(self, record):
        if isinstance(record.args, tuple):
            record.args = tuple("/mpesa/callback/[hidden]"
                                if isinstance(a, str) and a.startswith("/mpesa/callback/") else a
                                for a in record.args)
        return True


def receive(audit, gateway, payload: dict) -> None:
    event = service.parse_callback(payload)
    request = event and audit.mpesa_request(event["checkout_id"])
    if not request:
        log.warning("Ignored an M-PESA confirmation that matches no request.")
        return
    audit.add_mpesa_event(event["checkout_id"], "callback", event["result_code"], event["result_desc"],
                          event["receipt"], event["amount"])
    service.settle(audit, gateway, event["checkout_id"])


def simulate_payment(audit, gateway, request: dict, pays: bool) -> str:
    """Stand in for the customer and for M-PESA. Simulator only; callers check that."""
    checkout_id = request["checkout_request_id"]
    gateway.outcomes[checkout_id] = 0 if pays else 1032
    answer = {"CheckoutRequestID": checkout_id, "ResultCode": gateway.outcomes[checkout_id],
              "ResultDesc": "Simulated: paid" if pays else "Simulated: cancelled by the customer"}
    if pays:
        answer["CallbackMetadata"] = {"Item": [
            {"Name": "Amount", "Value": request["amount"] / 100},
            {"Name": "MpesaReceiptNumber", "Value": "SIM" + secrets.token_hex(5).upper()}]}
    receive(audit, gateway, {"Body": {"stkCallback": answer}})
    return service.status(audit.mpesa_request(checkout_id))


def add_mpesa_routes(app: FastAPI, gateway, may, audit_store) -> None:
    viewer, cashier = may("view"), may("payments")
    logging.getLogger("uvicorn.access").addFilter(HideCallbackToken())

    def connected():
        if gateway is None:
            raise HTTPException(503, "M-PESA is not set up (CREDITMIND_MPESA).")
        return gateway

    def known(audit, checkout_id: str) -> dict:
        request = audit.mpesa_request(checkout_id)
        if request is None:
            raise HTTPException(404, "No such request.")
        return request

    @app.get("/v1/mpesa", dependencies=[Depends(viewer)])
    def mpesa_status():
        return {"enabled": gateway is not None, "simulated": bool(gateway and gateway.simulated)}

    @app.post("/v1/loans/{loan_id}/mpesa", status_code=201)
    def ask_to_pay(loan_id: UUID, body: Prompt, user=Depends(cashier), audit=Depends(audit_store),
                   mpesa=Depends(connected)):
        try:
            phone = service.normalise_phone(body.phone)
        except ValueError as error:
            raise HTTPException(400, str(error))
        if not audit.open_for_request(loan_id, body.amount):
            raise HTTPException(404, "No such loan.")
        try:
            merchant_id, checkout_id = mpesa.stk_push(phone, body.amount // 100, str(loan_id))
        except GatewayError as error:
            raise HTTPException(502, str(error))
        audit.save_mpesa_request(loan_id, user.name, service.mask_phone(phone), body.amount, merchant_id,
                                 checkout_id)
        return {"checkout_request_id": checkout_id, "status": "waiting"}

    @app.post("/v1/mpesa/{checkout_id}/check")
    def check(checkout_id: str, user=Depends(cashier), audit=Depends(audit_store), mpesa=Depends(connected)):
        known(audit, checkout_id)
        return {"status": service.settle(audit, mpesa, checkout_id)}

    @app.post("/v1/mpesa/{checkout_id}/simulate")
    def simulate(checkout_id: str, body: Simulation, user=Depends(cashier), audit=Depends(audit_store),
                 mpesa=Depends(connected)):
        if not mpesa.simulated:
            raise HTTPException(404, "Only the simulator can do this.")
        return {"status": simulate_payment(audit, mpesa, known(audit, checkout_id), body.pays)}

    @app.post("/mpesa/callback/{token}", include_in_schema=False)
    def callback(token: str, payload: dict, audit=Depends(audit_store), mpesa=Depends(connected)):
        if not secrets.compare_digest(token.encode(), mpesa.token.encode()):
            raise HTTPException(404, "Not Found")
        receive(audit, mpesa, payload)
        return ACCEPTED

    @app.post("/v1/reconciliation", dependencies=[Depends(viewer)])
    def reconciliation(body: Statement, audit=Depends(audit_store)):
        try:
            rows = statement.parse(body.statement)
        except ValueError as error:
            raise HTTPException(400, str(error))
        return statement.reconcile(rows, audit.all_payments())
