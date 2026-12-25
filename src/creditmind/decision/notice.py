"""The letter an applicant receives: what was decided, why, and what they can do."""
import tomllib
from pathlib import Path

SETTINGS = ("lender", "contact", "review_days", "example")

# plain words for the policy checks; the officer's internal figures are not repeated
CHECKS = {
    "instalment_to_income": "The repayment instalment is high compared with your income.",
    "credit_to_income": "The loan amount is high compared with your income.",
    "credit_to_goods": "The loan amount is high compared with the price of the goods.",
    "minimum_age": "You are below the minimum age for this loan.",
    "credit_information": "Too little credit history information was available.",
    "model_risk": "An automated estimate of repayment risk needed a person to look more closely.",
}
FACTORS = {
    "AGE_YEARS": "your age",
    "YEARS_EMPLOYED": "how long you have been in your current job",
    "AMT_INCOME_TOTAL": "your income",
    "AMT_CREDIT": "the loan amount",
    "AMT_ANNUITY": "the repayment instalment",
    "AMT_GOODS_PRICE": "the price of the goods",
    "EXT_SOURCE_1": "a credit score from an outside provider",
    "EXT_SOURCE_2": "a credit score from an outside provider",
    "EXT_SOURCE_3": "a credit score from an outside provider",
    "NAME_EDUCATION_TYPE": "your education level",
    "OCCUPATION_TYPE": "your occupation",
    "NAME_INCOME_TYPE": "your type of income",
    "CREDIT_TO_INCOME_RATIO": "the loan amount compared with your income",
    "ANNUITY_TO_INCOME_RATIO": "the instalment compared with your income",
}
OUTCOMES = {
    "approve": "Your application was approved.",
    "decline": "Your application was not approved.",
    "refer": "Your application needs a further look before a decision can be made.",
}


def load_settings(path: Path) -> dict:
    settings = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    if sorted(settings) != sorted(SETTINGS):
        raise ValueError(f"{path} must define exactly: {', '.join(SETTINGS)}")
    return settings


def flagged_points(result: dict) -> list[str]:
    points = [CHECKS[c["check"]] for c in result.get("checks", [])
              if c["status"] != "pass" and c["check"] in CHECKS]
    increases = (result.get("explanation") or {}).get("increases_risk", [])
    named = []
    for factor in increases:
        text = FACTORS.get(factor["feature"], factor["label"][0].lower() + factor["label"][1:])
        if text not in named:
            named.append(text)
    return points + [f"Information about {text} raised the estimated risk." for text in named[:4]]


def build_notice(record: dict, explanation: str, settings: dict) -> dict:
    """record is a stored assessment with at least one decision."""
    decision = record["decisions"][-1]["decision"]
    return {
        "lender": settings["lender"],
        "contact": settings["contact"],
        "review_days": settings["review_days"],
        "example": settings["example"],
        "application_id": record["application_id"],
        "consent_reference": record.get("consent_reference"),
        "outcome": OUTCOMES[decision],
        "explanation": explanation,
        # reasons are only owed when the answer is not a yes
        "flagged": [] if decision == "approve" else flagged_points(record["result"]),
    }
