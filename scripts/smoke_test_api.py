"""End-to-end checks against a running API.

Needs the server running, CREDITMIND_API_KEY set to the same key, and
artifacts/example_request.json from: scripts/make_example_request.py 100002
"""
import json
import os
import sys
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
    ("number sent as text", {"AMT_CREDIT": "5000"}, 422, "AMT_CREDIT"),
]


def main():
    key = os.environ.get("CREDITMIND_API_KEY")
    if not key:
        raise SystemExit("Set CREDITMIND_API_KEY to the key the server was started with.")
    application = json.loads((PROJECT_ROOT / "artifacts" / "example_request.json").read_text(encoding="utf-8"))

    failures = 0

    def report(name, ok, detail):
        nonlocal failures
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name:<24} {detail}")

    try:
        httpx.get(f"{BASE}/health", timeout=10)
    except httpx.TransportError:
        raise SystemExit(f"No server answering at {BASE}. Start it, wait for 'Uvicorn running', then retry.")

    with httpx.Client(base_url=BASE, timeout=30) as client:
        report("health", client.get("/health").status_code == 200, "")
        url = "/v1/assessments"
        for name, headers in [("no key", {}), ("wrong key", {"X-API-Key": "wrong"})]:
            code = client.post(url, json=application, headers=headers).status_code
            report(name, code == 401, f"HTTP {code}")

        for name, change, expected, flagged in CASES:
            response = client.post(url, json=application | change, headers={"X-API-Key": key})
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

        auth = {"X-API-Key": key}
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

    print(f"\n{failures} failed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
