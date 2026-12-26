import logging
from datetime import date

import pytest

from creditmind.api.app import load_mpesa_settings
from creditmind.api.mpesa import HideCallbackToken
from creditmind.lending.products import quote
from creditmind.mpesa import service, statement
from creditmind.mpesa.gateway import Daraja, Simulator, load_gateway
from test_lending import CATALOGUE


@pytest.mark.parametrize("typed", ["0712 345 678", "+254712345678", "254-712-345-678"])
def test_phone_numbers(typed):
    assert service.normalise_phone(typed) == "254712345678"
    assert service.mask_phone("254712345678") == "2547*****678"


def test_wrong_phone_number():
    with pytest.raises(ValueError):
        service.normalise_phone("12345")


def test_callback_keeps_no_phone_number():
    event = service.parse_callback({"Body": {"stkCallback": {
        "CheckoutRequestID": "ws_1", "ResultCode": 0, "ResultDesc": "ok", "CallbackMetadata": {"Item": [
            {"Name": "Amount", "Value": 3314}, {"Name": "MpesaReceiptNumber", "Value": "ABC123"},
            {"Name": "PhoneNumber", "Value": 254712345678}]}}}})
    assert event == {"checkout_id": "ws_1", "result_code": 0, "result_desc": "ok", "receipt": "ABC123",
                     "amount": 331_400}
    assert service.parse_callback({"Body": "rubbish"}) is None


def test_status_never_says_paid_without_a_posting():
    ok = {"result_code": 0, "receipt": "R", "amount": 100}
    of = lambda callback, code, posted=False: service.status(
        {"posted": posted, "callback": callback, "query_code": code, "amount": 100})
    assert of(ok, 0, posted=True) == "paid"
    assert of(None, None) == "waiting"
    assert of(ok, None) == "unconfirmed"
    assert of(ok, 1032) == "needs_attention"  # the confirmation and M-PESA disagree
    assert of(ok | {"amount": 1}, 0) == "needs_attention"
    assert of({"result_code": 1032, "receipt": None, "amount": None}, 1032) == "failed"
    assert of(None, 0) == "needs_attention"  # paid, but the receipt never arrived


def test_every_scheduled_amount_is_a_whole_shilling():
    for product in CATALOGUE.products.values():
        for months in (product.min_months, 7, product.max_months):
            if not product.min_months <= months <= product.max_months:
                continue
            for frequency in product.frequencies:
                rows = quote(product, product.min_amount + 12_300, months, frequency, date(2027, 1, 1))["schedule"]
                assert all(row[k] % 100 == 0 and row[k] >= 0 for row in rows
                           for k in ("principal", "interest", "fee"))


def test_statement_comparison():
    text = "Receipt No.,Paid In,Withdrawn\nA,\"1,000.00\",\nB,50,\nC,70,\nD,80,\nE,,500\n"
    books = [{"reference": r, "amount": a, "recorded_by": "mpesa", "reversed": v}
             for r, a, v in [("A", 100_000, False), ("B", 6_000, False), ("C", 7_000, True), ("Z", 900, False)]]
    result = statement.reconcile(statement.parse(text), books)
    assert result["matched"] == 1
    assert [x["reference"] for x in result["amount_differs"]] == ["B"]
    assert [x["reference"] for x in result["reversed"]] == ["C"]
    assert [x["reference"] for x in result["not_in_books"]] == ["D"]
    assert [x["reference"] for x in result["not_in_statement"]] == ["Z"]
    with pytest.raises(ValueError):
        statement.parse("a,b\n1,2\n")


def test_live_mpesa_needs_every_setting():
    assert load_gateway({}) is None
    assert isinstance(load_gateway({"CREDITMIND_MPESA": "simulator"}), Simulator)
    with pytest.raises(ValueError, match="CREDITMIND_MPESA_SECRET"):
        load_gateway({"CREDITMIND_MPESA": "sandbox"})
    settings = {f"CREDITMIND_MPESA_{n}": "x" for n in ("KEY", "SECRET", "SHORTCODE", "PASSKEY")}
    settings |= {"CREDITMIND_MPESA": "sandbox", "CREDITMIND_MPESA_CALLBACK_URL": "http://a",
                 "CREDITMIND_MPESA_CALLBACK_TOKEN": "t" * 24}
    with pytest.raises(ValueError, match="https"):
        load_gateway(settings)
    assert isinstance(load_gateway(settings | {"CREDITMIND_MPESA_CALLBACK_URL": "https://a"}), Daraja)


def test_callback_secret_stays_out_of_the_access_log():
    record = logging.LogRecord("uvicorn.access", 20, "", 0, "%s %s %s %s %s",
                               ("ip", "POST", "/mpesa/callback/secret-token", "1.1", 200), None)
    HideCallbackToken().filter(record)
    assert "secret-token" not in record.getMessage()


def test_only_mpesa_lines_are_read_from_env_file(tmp_path, monkeypatch):
    env = {"CREDITMIND_MPESA": "simulator"}
    monkeypatch.setattr("os.environ", env)
    path = tmp_path / ".env"
    path.write_text("# x\nPOSTGRES_PASSWORD=p\nCREDITMIND_MPESA=sandbox\nCREDITMIND_MPESA_SHORTCODE=174379\n"
                    "CREDITMIND_MPESA_KEY=\n", encoding="utf-8")
    load_mpesa_settings(path)
    load_mpesa_settings(tmp_path / "absent")
    assert env == {"CREDITMIND_MPESA": "simulator", "CREDITMIND_MPESA_SHORTCODE": "174379"}
