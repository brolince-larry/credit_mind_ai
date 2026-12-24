"""Plain lending-policy checks, independent of the machine-learning model.

Checks use only what the applicant actually provided. A missing value gives
"cannot_assess"; it is never filled in and never counts as a pass.
"""
import tomllib
from dataclasses import dataclass
from pathlib import Path

PASS, REVIEW, CANNOT_ASSESS = "pass", "review", "cannot_assess"
EXTERNAL_SCORES = ("EXT_SOURCE_1", "EXT_SOURCE_2", "EXT_SOURCE_3")
REQUIRED_LIMITS = (
    "max_instalment_to_income", "max_credit_to_income", "max_credit_to_goods",
    "min_age", "min_external_scores", "max_probability_of_default",
)


@dataclass(frozen=True)
class CheckResult:
    check: str
    status: str
    value: float | None
    limit: float
    message: str


@dataclass(frozen=True)
class Policy:
    version: str
    example: bool
    limits: dict[str, float]

    @classmethod
    def load(cls, path: Path) -> "Policy":
        data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
        limits = data["limits"]
        # a misspelt or forgotten limit must stop the system, not skip a check
        if set(limits) != set(REQUIRED_LIMITS):
            raise ValueError(f"Policy limits must be exactly {sorted(REQUIRED_LIMITS)}")
        return cls(data["version"], data["example"], limits)


def _ratio(application: dict, numerator: str, denominator: str) -> float | None:
    top, bottom = application.get(numerator), application.get(denominator)
    if top is None or bottom is None or top < 0 or bottom <= 0:
        return None
    return top / bottom


def _compare(check: str, label: str, value, limit, *, at_most: bool) -> CheckResult:
    if value is None:
        return CheckResult(check, CANNOT_ASSESS, None, limit,
                           f"{label}: required information is missing or invalid")
    ok = value <= limit if at_most else value >= limit
    bound = "maximum" if at_most else "minimum"
    return CheckResult(check, PASS if ok else REVIEW, value, limit,
                       f"{label}: {value:.2f} ({bound} {limit:g})")


def check_model_risk(probability: float | None, policy: Policy) -> CheckResult:
    """A high score asks for a person to look; it never rejects by itself."""
    limit = policy.limits["max_probability_of_default"]
    if probability is None:
        return CheckResult("model_risk", CANNOT_ASSESS, None, limit,
                           "Model probability of default: no score available")
    return CheckResult("model_risk", PASS if probability <= limit else REVIEW, probability, limit,
                       f"Model probability of default: {probability:.1%} (maximum {limit:.0%})")


def run_checks(application: dict, policy: Policy) -> list[CheckResult]:
    limits = policy.limits
    days_birth = application.get("DAYS_BIRTH")
    age = None if days_birth is None or days_birth >= 0 else -days_birth / 365.25
    scores = sum(application.get(name) is not None for name in EXTERNAL_SCORES)

    return [
        _compare("instalment_to_income", "Instalment to income",
                 _ratio(application, "AMT_ANNUITY", "AMT_INCOME_TOTAL"),
                 limits["max_instalment_to_income"], at_most=True),
        _compare("credit_to_income", "Loan amount to income",
                 _ratio(application, "AMT_CREDIT", "AMT_INCOME_TOTAL"),
                 limits["max_credit_to_income"], at_most=True),
        _compare("credit_to_goods", "Loan amount to goods price",
                 _ratio(application, "AMT_CREDIT", "AMT_GOODS_PRICE"),
                 limits["max_credit_to_goods"], at_most=True),
        _compare("minimum_age", "Age", age, limits["min_age"], at_most=False),
        _compare("credit_information", "External credit scores available",
                 scores, limits["min_external_scores"], at_most=False),
    ]
