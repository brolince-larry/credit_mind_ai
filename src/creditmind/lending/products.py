"""Loan products and what a loan would cost.

Money is held in cents, but every amount in a schedule is a whole shilling, which is all M-PESA takes.
"""
import calendar
import hashlib
import tomllib
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

PER_YEAR = {"daily": 365, "weekly": 52, "monthly": 12}


@dataclass(frozen=True)
class Product:
    id: str
    name: str
    min_amount: int
    max_amount: int
    deposit_share: float
    interest: str  # "flat" on the whole principal, or "reducing" balance
    annual_rate: float
    fee_rate: float
    frequencies: tuple[str, ...]
    min_months: int
    max_months: int


@dataclass(frozen=True)
class Catalogue:
    version: str
    sha256: str
    example: bool
    currency: str
    max_share_of_disposable: float
    offer_valid_days: int
    products: dict[str, Product]

    @classmethod
    def load(cls, path: Path) -> "Catalogue":
        raw = Path(path).read_bytes()
        data = tomllib.loads(raw.decode("utf-8"))
        products = {}
        for entry in data["product"]:
            # a misspelt or missing setting fails here rather than changing a price
            product = Product(**{**entry, "min_amount": entry["min_amount"] * 100,
                                 "max_amount": entry["max_amount"] * 100,
                                 "frequencies": tuple(entry["frequencies"])})
            if (product.interest not in ("flat", "reducing") or not set(product.frequencies) <= set(PER_YEAR)
                    or not 0 <= product.deposit_share < 1 or product.annual_rate < 0 or product.fee_rate < 0
                    or product.id in products):
                raise ValueError(f"Invalid loan product: {product.id}")
            products[product.id] = product
        return cls(data["version"], hashlib.sha256(raw).hexdigest(), data["example"], data["currency"],
                   data["max_share_of_disposable"], data["offer_valid_days"], products)

    def describe(self) -> dict:
        return {"version": self.version, "example": self.example, "currency": self.currency,
                "products": [asdict(p) for p in self.products.values()]}


def _cents(value: Decimal) -> int:
    """Cents, rounded to the nearest whole shilling."""
    return int((value / 100).quantize(Decimal(1), ROUND_HALF_UP)) * 100


def _split(total: int, parts: int) -> list[int]:
    """Equal shares that add up exactly; the last one takes the rounding."""
    share = total // parts // 100 * 100
    return [share] * (parts - 1) + [total - share * (parts - 1)]


def add_months(day: date, months: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


def due_date(start: date, frequency: str, number: int) -> date:
    if frequency == "monthly":
        return add_months(start, number)
    return start + timedelta(days=number * (1 if frequency == "daily" else 7))


def quote(product: Product, amount: int, months: int, frequency: str, start: date) -> dict:
    """The full cost and every instalment. `amount` is the price of the goods, or the cash asked for."""
    if not product.min_amount <= amount <= product.max_amount:
        raise ValueError(f"Amount must be between {product.min_amount // 100:,} and {product.max_amount // 100:,}.")
    if amount % 100:
        raise ValueError("Enter the amount in whole shillings.")
    if not product.min_months <= months <= product.max_months:
        raise ValueError(f"Term must be {product.min_months} to {product.max_months} months.")
    if frequency not in product.frequencies:
        raise ValueError(f"{product.name} can be repaid {', '.join(product.frequencies)}.")

    deposit = _cents(Decimal(amount) * Decimal(str(product.deposit_share)))
    principal = amount - deposit
    count = months if frequency == "monthly" else round(months * PER_YEAR[frequency] / 12)
    rate = Decimal(str(product.annual_rate))

    if product.interest == "flat":
        interests = _split(_cents(principal * rate * months / 12), count)
        principals = _split(principal, count)
    else:
        periodic = rate / PER_YEAR[frequency]
        payment = (Decimal(principal) / count if periodic == 0
                   else principal * periodic / (1 - (1 + periodic) ** -count))
        interests, principals, left = [], [], principal
        for number in range(1, count + 1):
            interest = _cents(left * periodic)
            part = left if number == count else min(left, _cents(payment) - interest)
            interests.append(interest)
            principals.append(part)
            left -= part
    fees = _split(_cents(principal * Decimal(str(product.fee_rate))), count)

    schedule = [{"number": n + 1, "due": due_date(start, frequency, n + 1).isoformat(),
                 "principal": principals[n], "interest": interests[n], "fee": fees[n],
                 "amount": principals[n] + interests[n] + fees[n]} for n in range(count)]
    total = sum(row["amount"] for row in schedule)
    return {
        "product_id": product.id, "product_name": product.name, "amount": amount, "deposit": deposit,
        "principal": principal, "interest": sum(interests), "fee": sum(fees), "total_repayable": total,
        "cost_of_credit": total - principal, "months": months, "frequency": frequency,
        "instalment": schedule[0]["amount"], "annual_rate": product.annual_rate,
        "interest_method": product.interest, "schedule": schedule,
    }


def affordability(instalment: int, frequency: str, income: int, expenses: int, obligations: int,
                  max_share: float) -> dict:
    """Can the applicant pay this from what is left each month? Figures are as the applicant gave them."""
    monthly = round(instalment * PER_YEAR[frequency] / 12)
    disposable = income - expenses - obligations
    limit = max(0, int(disposable * max_share))
    return {"monthly_income": income, "monthly_expenses": expenses, "monthly_obligations": obligations,
            "disposable": disposable, "monthly_instalment": monthly, "limit": limit,
            "left_after": disposable - monthly, "max_share": max_share, "affordable": 0 < monthly <= limit}
