"""The collections queue through the API and a real database."""
from datetime import date, timedelta
from uuid import uuid4

import psycopg

from test_lending_flow import (ADMIN, AUDITOR, COL, URL, approved, client, disburse,  # noqa: F401
                               pytestmark, store)


def overdue_loan(client, details: dict | None = None) -> str:  # noqa: F811
    """A loan whose first instalment fell due ten days ago. Schedules cannot be changed, so it is written directly."""
    assessment, applicant = approved(client)
    if details:  # before the loan exists, as in real use; afterwards a phone needs a second person
        client.post(f"/v1/customers/{applicant}/details", json=details).raise_for_status()
    loan = disburse(client, assessment)
    past = (date.today() - timedelta(days=10)).isoformat()
    with psycopg.connect(URL) as connection:
        connection.execute("ALTER TABLE loans DISABLE TRIGGER loans_append_only")
        connection.execute("UPDATE loans SET schedule = jsonb_set(schedule, '{0,due}', to_jsonb(%s::text)) WHERE id = %s",
                           (past, loan))
        connection.execute("ALTER TABLE loans ENABLE TRIGGER loans_append_only")
    return loan


def entry(client, loan, who=COL) -> dict:  # noqa: F811
    queue = client.get("/v1/collections", headers=who).json()
    return next(x for x in queue["items"] if x["loan_id"] == loan)


def test_queue_follows_notes_and_masks_phones(client):  # noqa: F811
    loan = overdue_loan(client, {"full_name": "Amina Otieno", "phone": "0712345678"})

    found = entry(client, loan)
    assert found["state"] == "not_contacted" and found["days_overdue"] == 10 and found["arrears"] > 0
    assert found["full_name"] == "Amina Otieno" and found["phone"] == "254712345678"
    assert entry(client, loan, AUDITOR)["phone"] == "2547*****678"

    notes = f"/v1/loans/{loan}/notes"
    promise = {"kind": "promise", "note": "Will pay Friday", "promised_amount": 100_000,
               "promised_on": (date.today() + timedelta(days=3)).isoformat()}
    assert client.post(notes, json=promise, headers=COL).status_code == 201
    found = entry(client, loan)
    assert found["state"] == "promised" and found["promise"]["amount"] == 100_000
    assert found["last_note"]["note"] == "Will pay Friday"


def test_promises_need_an_amount_and_a_future_date(client):  # noqa: F811
    notes = f"/v1/loans/{disburse(client, approved(client)[0])}/notes"
    promise = {"kind": "promise", "note": "Will pay", "promised_amount": 100, "promised_on": date.today().isoformat()}
    assert client.post(notes, json=promise | {"promised_amount": None}, headers=COL).status_code == 400
    past = (date.today() - timedelta(days=1)).isoformat()
    assert client.post(notes, json=promise | {"promised_on": past}, headers=COL).status_code == 400
    assert client.post(notes, json=promise, headers=COL).status_code == 201
    assert client.get("/v1/collections", headers=ADMIN).status_code == 403
