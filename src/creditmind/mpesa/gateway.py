"""Talking to Safaricom's Daraja API, or pretending to for development.

Check request and response fields against the Daraja portal before going live.
"""
import base64
import json
import secrets
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

HOSTS = {"sandbox": "https://sandbox.safaricom.co.ke", "production": "https://api.safaricom.co.ke"}
NAIROBI = timezone(timedelta(hours=3))


class GatewayError(Exception):
    """M-PESA could not be reached or refused the request."""


class Simulator:
    """No money and no network. A request succeeds only when someone says the customer paid."""
    simulated = True

    def __init__(self, token: str | None = None):
        self.token = token or secrets.token_urlsafe(24)
        self.outcomes: dict[str, int] = {}

    def stk_push(self, phone: str, shillings: int, reference: str) -> tuple[str, str]:
        key = secrets.token_hex(8)
        return f"SIM-M-{key}", f"SIM-C-{key}"

    def query(self, checkout_id: str) -> int | None:
        return self.outcomes.get(checkout_id)


class Daraja:
    simulated = False

    def __init__(self, mode: str, key: str, secret: str, shortcode: str, passkey: str, callback_url: str,
                 token: str):
        self.host = HOSTS[mode]
        self.credentials = base64.b64encode(f"{key}:{secret}".encode()).decode()
        self.shortcode, self.passkey, self.token = shortcode, passkey, token
        self.callback = f"{callback_url.rstrip('/')}/mpesa/callback/{token}"
        self._access, self._expires = "", 0.0

    def _send(self, path: str, headers: dict, body: dict | None = None) -> dict:
        request = urllib.request.Request(self.host + path, headers=headers,
                                         data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return json.load(response)
        # only M-PESA's own error message is kept, never the request we sent
        except urllib.error.HTTPError as error:
            try:
                reason = str(json.load(error).get("errorMessage", ""))[:200]
            except (OSError, ValueError, AttributeError):
                reason = ""
            raise GatewayError(f"M-PESA answered {error.code}. {reason}".strip()) from None
        except (OSError, ValueError) as error:
            raise GatewayError(f"M-PESA could not be reached ({type(error).__name__}).") from None

    def _post(self, path: str, body: dict) -> dict:
        if time.time() >= self._expires:
            reply = self._send("/oauth/v1/generate?grant_type=client_credentials",
                               {"Authorization": f"Basic {self.credentials}"})
            self._access = reply["access_token"]
            self._expires = time.time() + int(reply.get("expires_in", 3600)) - 60
        stamp = datetime.now(NAIROBI).strftime("%Y%m%d%H%M%S")
        password = base64.b64encode(f"{self.shortcode}{self.passkey}{stamp}".encode()).decode()
        return self._send(path, {"Authorization": f"Bearer {self._access}", "Content-Type": "application/json"},
                          {"BusinessShortCode": self.shortcode, "Password": password, "Timestamp": stamp} | body)

    def stk_push(self, phone: str, shillings: int, reference: str) -> tuple[str, str]:
        reply = self._post("/mpesa/stkpush/v1/processrequest", {
            "TransactionType": "CustomerPayBillOnline", "Amount": shillings, "PartyA": phone,
            "PartyB": self.shortcode, "PhoneNumber": phone, "CallBackURL": self.callback,
            "AccountReference": reference[:12], "TransactionDesc": "Repayment"})
        if str(reply.get("ResponseCode")) != "0":
            raise GatewayError("M-PESA did not accept the request.")
        return reply["MerchantRequestID"], reply["CheckoutRequestID"]

    def query(self, checkout_id: str) -> int | None:
        """The result code, or None while M-PESA cannot say."""
        try:
            reply = self._post("/mpesa/stkpushquery/v1/query", {"CheckoutRequestID": checkout_id})
            return int(reply["ResultCode"])
        except (GatewayError, KeyError, ValueError):
            return None


def load_gateway(env: dict):
    """CREDITMIND_MPESA = off (default), simulator, sandbox or production."""
    mode = env.get("CREDITMIND_MPESA", "off").lower()
    if mode == "off":
        return None
    if mode == "simulator":
        return Simulator(env.get("CREDITMIND_MPESA_CALLBACK_TOKEN"))
    if mode not in HOSTS:
        raise ValueError("CREDITMIND_MPESA must be off, simulator, sandbox or production.")
    names = ("KEY", "SECRET", "SHORTCODE", "PASSKEY", "CALLBACK_URL", "CALLBACK_TOKEN")
    values = [env.get(f"CREDITMIND_MPESA_{name}", "") for name in names]
    missing = [f"CREDITMIND_MPESA_{name}" for name, value in zip(names, values) if not value]
    if missing:
        raise ValueError(f"Set {', '.join(missing)}.")
    if not values[4].startswith("https://") or len(values[5]) < 24:
        raise ValueError("The callback address must be https and the callback token at least 24 characters.")
    return Daraja(mode, *values)
