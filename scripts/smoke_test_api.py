"""End-to-end checks against a running API.

Needs the server running, artifacts/example_request.json from
scripts/make_example_request.py 100002, and a way in: either CREDITMIND_USER and
CREDITMIND_PASSWORD (an officer account), or the server's CREDITMIND_API_KEY. If the account uses two-step
sign-in, set CREDITMIND_CODE to the current code from its authenticator app.

For an https address with a private certificate, set CREDITMIND_CA_CERT to it.
"""
import json
import os
import ssl
import sys
import time
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("CREDITMIND_URL", "http://127.0.0.1:8000")

# name, fields to change, expected HTTP status, check or field expected to be flagged
CASES = [
    ("unchanged application", {}, 200, "model_risk"),
    ("large instalment", {"AMT_ANNUITY": 100_000}, 200, "instalment_to_income"),
    ("under age", {"DAYS_BIRTH": -6000}, 200, "minimum_age"),
    ("no credit scores", {"EXT_SOURCE_1": None, "EXT_SOURCE_2": None, "EXT_SOURCE_3": None},
     200, "credit_information"),
    ("implausible income", {"AMT_INCOME_TOTAL": 20_000_000}, 200, "model_risk"),
    ("misspelt field", {"AMT_INCOM": 1}, 422, "AMT_INCOM"),
    ("gender sent", {"CODE_GENDER": "F"}, 422, "CODE_GENDER"),
    ("acquaintance field sent", {"DEF_30_CNT_SOCIAL_CIRCLE": 1}, 422, "DEF_30_CNT_SOCIAL_CIRCLE"),
    ("no consent", {"consent_reference": ""}, 422, "consent_reference"),
    ("number sent as text", {"AMT_CREDIT": "5000"}, 422, "AMT_CREDIT"),
]


def main():
    user, password = os.environ.get("CREDITMIND_USER"), os.environ.get("CREDITMIND_PASSWORD")
    key = os.environ.get("CREDITMIND_API_KEY")
    if not (user and password) and not key:
        raise SystemExit("Set CREDITMIND_USER and CREDITMIND_PASSWORD, or CREDITMIND_API_KEY.")
    application = json.loads((PROJECT_ROOT / "artifacts" / "example_request.json").read_text(encoding="utf-8"))

    failures = 0

    def report(name, ok, detail):
        nonlocal failures
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name:<24} {detail}")

    certificate = os.environ.get("CREDITMIND_CA_CERT")
    options = {"base_url": BASE, "timeout": 30,
               "verify": ssl.create_default_context(cafile=certificate) if certificate else True}
    try:
        httpx.get(f"{BASE}/health", timeout=10, verify=options["verify"])
    except httpx.TransportError as error:
        raise SystemExit(f"No server answering at {BASE} ({error}).")

    application["consent_reference"] = "SMOKE-TEST"
    application["SK_ID_CURR"] = 900_000_000 + int(time.time()) % 100_000_000
    url = "/v1/assessments"
    with httpx.Client(**options) as stranger:
        report("health", stranger.get("/health").status_code == 200, "")
        for name, headers in [("not signed in", {}), ("wrong key", {"X-API-Key": "wrong"})]:
            code = stranger.post(url, json=application, headers=headers).status_code
            report(name, code == 401, f"HTTP {code}")

    with httpx.Client(**options) as client:
        if user and password:
            browser = {"X-CreditMind": "1"}
            credentials = {"username": user, "password": password, "code": os.environ.get("CREDITMIND_CODE")}
            signed_in = client.post("/v1/session", json=credentials, headers=browser)
            report("sign in", signed_in.status_code == 200, f"HTTP {signed_in.status_code}")
            if signed_in.status_code != 200:
                sys.exit(1)
            if signed_in.json().get("two_step_required") and not signed_in.json()["two_step"]:
                raise SystemExit("Set up two-step sign-in for this account first.")
            client.headers.update(browser)  # the client keeps the session cookie itself
            auth = {}
        else:
            auth = {"X-API-Key": key}

        for name, change, expected, flagged in CASES:
            response = client.post(url, json=application | change, headers=auth)
            body = response.json()
            if response.status_code != expected:
                report(name, False, f"HTTP {response.status_code}: {body}")
            elif expected == 422:
                report(name, body["detail"][0]["field"] == flagged, f"HTTP 422 on {flagged}")
            else:
                flags = [c["check"] for c in body["checks"] if c["status"] != "pass"]
                score = body["model"]
                shown = f"{score['probability_of_default']:.1%}" if score else "no score"
                report(name, flagged in flags and body["status"] == "needs_review",
                       f"{shown:<9} flagged: {', '.join(flags)}")

        saved = client.post(url, json=application, headers=auth).json()
        record = f"{url}/{saved.get('assessment_id')}"
        stored = client.get(record, headers=auth)
        report("assessment stored", stored.status_code == 200
               and stored.json()["model_version"] == saved.get("model_version"),
               saved.get("model_version", ""))
        decision = client.post(f"{record}/decisions", headers=auth,
                               json={"decision": "refer", "reason": "Smoke test"})
        decisions = client.get(record, headers=auth).json().get("decisions", [])
        report("decision recorded", decision.status_code == 201 and len(decisions) == 1,
               f"HTTP {decision.status_code}")
        notice = client.post(f"{record}/notice", headers=auth,
                             json={"explanation": "Smoke test of the applicant notice."})
        report("notice issued", notice.status_code == 201, f"HTTP {notice.status_code}")
        review = client.post(f"{record}/reviews", headers=auth, json={"statement": "Smoke test"})
        report("review recorded", review.status_code == 201, f"HTTP {review.status_code}")
        again = client.post(f"{record}/decisions", headers=auth,
                            json={"decision": "approve", "reason": "Smoke test"})
        report("same officer blocked", again.status_code == 409, f"HTTP {again.status_code}")
        if user and password:
            client.delete("/v1/session")
            code = client.get(url).status_code
            report("signed out", code == 401, f"HTTP {code}")

    print(f"\n{failures} failed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
