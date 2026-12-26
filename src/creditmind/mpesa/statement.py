"""Compare an M-PESA statement with the payments on the books."""
import csv
import io
from decimal import Decimal, InvalidOperation

REFERENCE_COLUMNS = ("receipt no.", "receipt no", "reference")
AMOUNT_COLUMNS = ("paid in", "amount")


def parse(text: str) -> list[tuple[str, int]]:
    rows = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    names = {(n or "").strip().lower(): n for n in rows.fieldnames or []}
    reference = next((names[n] for n in REFERENCE_COLUMNS if n in names), None)
    amount = next((names[n] for n in AMOUNT_COLUMNS if n in names), None)
    if not reference or not amount:
        raise ValueError("The file needs a 'Receipt No.' (or 'reference') and a 'Paid In' (or 'amount') column.")
    found = []
    for number, row in enumerate(rows, start=2):
        code, value = (row[reference] or "").strip(), (row[amount] or "").strip().replace(",", "")
        if not code or not value:
            continue  # money going out has no paid-in amount
        try:
            cents = int(Decimal(value) * 100)
        except (InvalidOperation, ValueError, OverflowError):
            raise ValueError(f"Line {number} has an amount that is not a number.")
        if cents > 0:
            found.append((code, cents))
    return found


def reconcile(statement: list[tuple[str, int]], payments: list[dict]) -> dict:
    books = {p["reference"]: p for p in payments if p["amount"] > 0}
    result = {"matched": 0, "amount_differs": [], "reversed": [], "not_in_books": [], "not_in_statement": []}
    for reference, amount in statement:
        entry = books.get(reference)
        if entry is None:
            result["not_in_books"].append({"reference": reference, "amount": amount})
        elif entry["reversed"]:
            result["reversed"].append({"reference": reference, "amount": amount})
        elif entry["amount"] != amount:
            result["amount_differs"].append({"reference": reference, "amount": amount, "books": entry["amount"]})
        else:
            result["matched"] += 1
    listed = {reference for reference, _ in statement}
    result["not_in_statement"] = [
        {"reference": p["reference"], "amount": p["amount"]} for p in books.values()
        if p["recorded_by"] == "mpesa" and not p["reversed"] and p["reference"] not in listed]
    return result
