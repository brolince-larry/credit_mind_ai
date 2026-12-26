"""When money received by M-PESA may be posted to a loan.

Confirmations are not signed, so one is never enough: it must name a request we made, for the
amount we asked, and M-PESA must confirm it when we ask.
"""
import re

from creditmind.storage.errors import Refused

PAID_BY = "mpesa"


def normalise_phone(text: str) -> str:
    digits = re.sub(r"[\s+-]", "", text)
    if digits.startswith("0"):
        digits = "254" + digits[1:]
    if not re.fullmatch(r"254[17]\d{8}", digits):
        raise ValueError("Enter a Kenyan mobile number, such as 0712 345 678.")
    return digits


def mask_phone(phone: str) -> str:
    return f"{phone[:4]}*****{phone[-3:]}"


def parse_callback(payload: dict) -> dict | None:
    """The parts we keep. The phone number is deliberately dropped."""
    try:
        body = payload["Body"]["stkCallback"]
        items = {i["Name"]: i.get("Value") for i in body.get("CallbackMetadata", {}).get("Item", [])}
        amount = items.get("Amount")
        return {"checkout_id": str(body["CheckoutRequestID"]), "result_code": int(body["ResultCode"]),
                "result_desc": str(body.get("ResultDesc", ""))[:200],
                "receipt": str(items["MpesaReceiptNumber"])[:40] if items.get("MpesaReceiptNumber") else None,
                "amount": None if amount is None else round(float(amount) * 100)}
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def status(request: dict) -> str:
    if request["posted"]:
        return "paid"
    callback, checked = request["callback"], request["query_code"]
    if callback is None:
        return "failed" if checked not in (None, 0) else "needs_attention" if checked == 0 else "waiting"
    if callback["result_code"] != 0:
        return "needs_attention" if checked == 0 else "failed"
    if callback["amount"] != request["amount"] or not callback["receipt"]:
        return "needs_attention"
    return "unconfirmed" if checked is None else "needs_attention"


def settle(store, gateway, checkout_id: str) -> str:
    """Ask M-PESA what happened and post the payment if everything agrees. Safe to repeat."""
    request = store.mpesa_request(checkout_id)
    if request["posted"]:
        return "paid"
    code = gateway.query(checkout_id)
    if code is not None:
        store.add_mpesa_event(checkout_id, "query", code)
    callback = request["callback"]
    if (code == 0 and callback and callback["result_code"] == 0 and callback["receipt"]
            and callback["amount"] == request["amount"]):
        try:
            store.add_payment(request["loan_id"], PAID_BY, request["amount"], callback["receipt"], checkout_id)
        except Refused:
            pass  # e.g. the loan was repaid meanwhile: the money needs a person
    return status(store.mpesa_request(checkout_id))
