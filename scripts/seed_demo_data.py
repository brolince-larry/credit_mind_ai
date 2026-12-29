"""Put made-up customers, applications and loans in the DEVELOPMENT database.

    python scripts/dev_database.py start
    python scripts/seed_demo_data.py

It only ever writes to the local development database, whatever .env says: audit
records cannot be edited or deleted, so made-up ones must not reach a real one.
Every step goes through the API, as if staff had done it, except the last: two
loans are back-dated so that Collections has something overdue. Needs the trained
models and artifacts/example_request.json.
"""
import datetime
import json
import logging
import os
import secrets
import sys
from pathlib import Path

import psycopg

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

DEV_DATABASE = "postgresql://postgres@127.0.0.1:55432/creditmind"
FIRST_CUSTOMER = 950001
NAMES = [("Amina Otieno", "0700100001"), ("Brian Kip", "0700100002"), ("Caro Wanjiru", "0700100003")]


def api_client():
    """The API inside this process, with one-off keys for three staff roles."""
    keys = {role: secrets.token_urlsafe(24) for role in ("officer", "finance", "collections")}
    os.environ["CREDITMIND_DATABASE_URL"] = DEV_DATABASE  # set first: it wins over .env
    os.environ["CREDITMIND_API_KEYS"] = ",".join(f"demo-{role}@{role}:{key}" for role, key in keys.items())
    os.environ["CREDITMIND_MPESA"] = "simulator"  # never a real payment prompt
    os.environ["CREDITMIND_SMS"] = "simulator"
    os.environ["CREDITMIND_ASSISTANT"] = "preview"

    from fastapi.testclient import TestClient

    from creditmind.api.app import create_default_app

    app = create_default_app()
    logging.disable(logging.INFO)  # one log line per request would bury the summary
    return TestClient(app), {role: {"X-API-Key": key} for role, key in keys.items()}


def seed(client, staff) -> list[str]:
    officer, finance = staff["officer"], staff["finance"]

    def post(url, who, data):
        response = client.post(url, headers=who, json=data)
        if not response.is_success:
            raise SystemExit(f"{url} failed with {response.status_code}: {response.text}")
        return response.json() if response.content else None

    example = json.loads((PROJECT_ROOT / "artifacts" / "example_request.json").read_text(encoding="utf-8"))
    example = {name: value for name, value in example.items() if value is not None}

    assessments = []
    for n in range(9):
        change = {"SK_ID_CURR": FIRST_CUSTOMER + n, "consent_reference": "DEMO-CONSENT"}
        if n % 3:  # stronger outside scores, so the results differ
            change |= {"EXT_SOURCE_1": 0.8, "EXT_SOURCE_2": 0.7, "EXT_SOURCE_3": 0.7}
        assessments.append(post("/v1/assessments", officer, example | change)["assessment_id"])

    for assessment, decision in zip(assessments, ["approve"] * 4 + ["decline", "refer"]):
        post(f"/v1/assessments/{assessment}/decisions", officer,
             {"decision": decision, "reason": "Payslips checked"})

    for n, (name, phone) in enumerate(NAMES):
        customer = f"/v1/customers/{FIRST_CUSTOMER + n}"
        post(f"{customer}/details", officer, {"full_name": name, "phone": phone})
        post(f"{customer}/identity", officer, {"outcome": "verified", "document": "national_id",
                                               "number": f"3950000{n}", "seen_in_person": True})

    loans = []
    for n, assessment in enumerate(assessments[:3]):
        offer = post(f"/v1/assessments/{assessment}/offers", officer, {
            "product_id": "phone", "amount": 2000000 + n * 500000, "months": 6, "frequency": "monthly",
            "monthly_income": 6000000, "monthly_expenses": 2500000, "monthly_obligations": 0})
        if n < 2:  # the third offer stays open, to show one waiting
            loan = post(f"/v1/offers/{offer['id']}/accept", finance,
                        {"agreement_reference": f"SEED-AG{n}", "disbursement_reference": f"SEED-D{n}"})
            loans.append(loan["loan_id"])

    post(f"/v1/loans/{loans[0]}/payments", finance, {"amount": 331400, "reference": "SEED-TX001"})
    push = post(f"/v1/loans/{loans[0]}/mpesa", finance, {"phone": NAMES[0][1], "amount": 100000})
    post(f"/v1/mpesa/{push['checkout_request_id']}/simulate", finance, {"pays": False})

    post(f"/v1/customers/{FIRST_CUSTOMER}/details", officer,
         {"full_name": NAMES[0][0], "phone": "0700100099"})  # waits for a second person
    return loans


def make_overdue(loans: list[str]) -> None:
    """Back-date the first two instalments. Needs the database owner, so it only works in development."""
    with psycopg.connect(DEV_DATABASE) as db:  # one transaction: the protection is never left off
        db.execute("ALTER TABLE loans DISABLE TRIGGER loans_append_only")
        for loan, days in zip(loans, (40, 9)):
            first, second = (str(datetime.date.today() - datetime.timedelta(days=d)) for d in (days, days - 1))
            db.execute("""UPDATE loans SET schedule = jsonb_set(jsonb_set(schedule, '{0,due}', to_jsonb(%s::text)),
                          '{1,due}', to_jsonb(%s::text)) WHERE id = %s""", (first, second, loan))
        db.execute("ALTER TABLE loans ENABLE TRIGGER loans_append_only")


def main():
    try:
        with psycopg.connect(DEV_DATABASE, connect_timeout=5) as db:
            done = db.execute("SELECT 1 FROM assessments WHERE application_id = %s", (FIRST_CUSTOMER,)).fetchone()
    except psycopg.Error as error:
        raise SystemExit("Could not read the development database. Start it with "
                         f"scripts/dev_database.py start, then scripts/init_database.py.\n{error}")
    if done:
        raise SystemExit("The demo data is already there; nothing was added.")

    client, staff = api_client()
    with client:
        make_overdue(seed(client, staff))
    print(f"Added 9 applications (customers {FIRST_CUSTOMER} to {FIRST_CUSTOMER + 8}), 3 offers, "
          "2 loans (both overdue), 1 payment and 1 phone change waiting for approval.")


if __name__ == "__main__":
    main()
