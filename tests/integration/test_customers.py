"""Customer search and page, through the API and a real database."""
from uuid import uuid4

import psycopg
import pytest

from test_lending_flow import (ADMIN, AUDITOR, FAY, KEY, URL, approved, client, disburse,  # noqa: F401
                               pytestmark, store)


def number_of(client, assessment) -> int:  # noqa: F811
    return client.get(f"/v1/assessments/{assessment}").json()["application_id"]


def search(client, text, **kwargs):  # noqa: F811
    response = client.post("/v1/customers/search", json={"text": text}, **kwargs)
    assert response.status_code == 200, response.text
    return response.json()


def test_find_by_name_phone_and_number(client):  # noqa: F811
    assessment, _ = approved(client)
    number = number_of(client, assessment)
    surname = f"Wanjiku{uuid4().hex[:8]}"
    phone = f"07{uuid4().int % 10**8:08d}"
    path = f"/v1/customers/{number}/details"
    assert client.post(path, json={"full_name": f"Amina {surname}", "phone": phone}).status_code == 201

    for text in (surname.lower(), phone, "254" + phone[1:], str(number)):
        assert number in [c["application_id"] for c in search(client, text, headers=AUDITOR)], text
    assert search(client, "%") == [] and search(client, "nobody-" + surname) == []
    assert number in [c["application_id"] for c in search(client, "")]


def test_customer_page_and_changes(client):  # noqa: F811
    assessment, _ = approved(client)
    number = number_of(client, assessment)
    path = f"/v1/customers/{number}/details"
    client.post(path, json={"full_name": "First Name", "phone": "0712345678"})
    loan = disburse(client, assessment)
    client.post(f"/v1/loans/{loan}/payments", json={"amount": 100_000, "reference": str(uuid4())}, headers=FAY)
    client.post(path, json={"full_name": "Second Name", "phone": "0712345678"})  # a name alone needs no approval

    page = client.get(f"/v1/customers/{number}", headers=AUDITOR).json()
    assert page["details"]["full_name"] == "Second Name" and page["details"]["phone"] == "254712345678"
    assert [a["application_id"] for a in page["assessments"]] == [number]
    assert page["loans"][0]["paid"] == 100_000 and len(page["loans"][0]["payments"]) == 1
    with psycopg.connect(URL) as connection:  # the earlier name is kept
        assert connection.execute("SELECT count(*) FROM customer_details WHERE application_id = %s",
                                  (number,)).fetchone() == (2,)


def test_who_may_see_and_change_customers(client):  # noqa: F811
    number = number_of(client, approved(client)[0])
    body = {"full_name": "Some One", "phone": "0712345678"}
    for who in (AUDITOR, FAY, ADMIN):
        assert client.post(f"/v1/customers/{number}/details", json=body, headers=who).status_code == 403
    assert client.get(f"/v1/customers/{number}", headers=ADMIN).status_code == 403
    assert client.post("/v1/customers/search", json={}, headers=ADMIN).status_code == 403
    assert client.post("/v1/customers/999999999999999/details", json=body).status_code == 404
    assert client.get("/v1/customers/999999999999999").status_code == 404
    assert client.post(f"/v1/customers/{number}/details", json=body | {"phone": "123456789"}).status_code == 400


def test_erasure_removes_name_and_phone(client, store):  # noqa: F811
    number = number_of(client, approved(client)[0])
    client.post(f"/v1/customers/{number}/details", json={"full_name": "To Be Erased", "phone": "0712345678"}, headers=KEY)
    store.erase_application(number, "request")
    assert client.get(f"/v1/customers/{number}").json()["details"] is None
