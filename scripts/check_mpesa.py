"""Send a KSh 1 payment request to Safaricom's SANDBOX and ask what happened.

    python scripts/check_mpesa.py 2547XXXXXXXX

Reads the CREDITMIND_MPESA_* settings from the environment or .env. Without a key and secret,
an hour-long access token can be given in CREDITMIND_MPESA_ACCESS_TOKEN. Posts nothing to any loan.
"""
import os
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from creditmind.api.app import load_mpesa_settings
from creditmind.mpesa.gateway import Daraja, GatewayError
from creditmind.mpesa.service import normalise_phone

RESULTS = {0: "paid", 1: "not enough money", 1032: "cancelled on the phone", 1037: "the phone did not respond",
           2001: "wrong PIN"}


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    try:
        phone = normalise_phone(sys.argv[1])
    except ValueError as error:
        raise SystemExit(str(error))
    load_mpesa_settings(PROJECT_ROOT / ".env")
    setting = lambda name: os.environ.get(f"CREDITMIND_MPESA_{name}", "")
    token = setting("ACCESS_TOKEN")
    needed = ["SHORTCODE", "PASSKEY", "CALLBACK_URL", "CALLBACK_TOKEN"] + ([] if token else ["KEY", "SECRET"])
    missing = [f"CREDITMIND_MPESA_{name}" for name in needed if not setting(name)]
    if missing:
        raise SystemExit(f"Set {', '.join(missing)} in .env.")

    # always the sandbox: a test must never charge anyone real money
    gateway = Daraja("sandbox", setting("KEY"), setting("SECRET"), setting("SHORTCODE"), setting("PASSKEY"),
                     setting("CALLBACK_URL"), setting("CALLBACK_TOKEN"))
    if token:
        gateway._access, gateway._expires = token, time.time() + 300
    try:
        _, checkout_id = gateway.stk_push(phone, 1, "TestRef")
    except GatewayError as error:
        raise SystemExit(f"FAILED  {error}")
    print(f"PASS    request accepted ({checkout_id})\n        answer the prompt on the phone; checking...")
    for _ in range(6):
        time.sleep(10)  # asking too soon is refused
        code = gateway.query(checkout_id)
        if code is not None:
            print(f"RESULT  {code}: {RESULTS.get(code, 'see the Daraja result codes')}")
            return
    print("RESULT  unknown: M-PESA did not say within a minute")


if __name__ == "__main__":
    main()
