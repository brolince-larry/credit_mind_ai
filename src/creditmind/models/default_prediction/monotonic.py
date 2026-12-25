"""Which way risk may move as an input rises. Everything not listed is left free.

The guarantee holds for income, external scores and job length because every
model column derived from each of them is constrained consistently. Age is
deliberately not listed: giving it a direction is a fairness decision.
"""
from creditmind.models.default_prediction.schema import FeatureSchema

DOWN, UP = -1, 1
DIRECTIONS = {
    # higher external score: never riskier
    "EXT_SOURCE_1": DOWN, "EXT_SOURCE_2": DOWN, "EXT_SOURCE_3": DOWN,
    # higher income: never riskier
    "AMT_INCOME_TOTAL": DOWN, "INCOME_PER_FAMILY_MEMBER": DOWN,
    "CREDIT_TO_INCOME_RATIO": UP, "ANNUITY_TO_INCOME_RATIO": UP,
    # longer in the job: never riskier (DAYS_EMPLOYED counts backwards)
    "DAYS_EMPLOYED": UP, "YEARS_EMPLOYED": DOWN, "EMPLOYMENT_TO_AGE_RATIO": DOWN,
}


def constraints_for(schema: FeatureSchema) -> list[int]:
    """One entry per model column, in the schema's order."""
    constraints = []
    for name, categories in schema.sources.items():
        constraints += [DIRECTIONS.get(name, 0)] if categories is None else [0] * len(categories)
    return constraints
