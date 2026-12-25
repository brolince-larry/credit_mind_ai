"""Which facts about one applicant pushed the model's score up or down.

Uses LightGBM's built-in SHAP values. They describe the model's raw score;
calibration never changes their direction. They are not percentage points.
"""
from creditmind.data.transformation.cleaner import UNEMPLOYED_SENTINEL
from creditmind.models.default_prediction.schema import FeatureSchema

LABELS = {
    "EXT_SOURCE_1": "External credit score 1",
    "EXT_SOURCE_2": "External credit score 2",
    "EXT_SOURCE_3": "External credit score 3",
    "AMT_INCOME_TOTAL": "Income",
    "AMT_CREDIT": "Loan amount",
    "AMT_ANNUITY": "Loan instalment",
    "AMT_GOODS_PRICE": "Price of goods",
    "DAYS_ID_PUBLISH": "ID document age (days)",
    "DAYS_REGISTRATION": "Registration change (days)",
    "DAYS_LAST_PHONE_CHANGE": "Last phone change (days)",
    "AGE_YEARS": "Age in years",
    "YEARS_EMPLOYED": "Years in current job",
    "CREDIT_TO_INCOME_RATIO": "Loan amount to income",
    "ANNUITY_TO_INCOME_RATIO": "Instalment to income",
    "CREDIT_TO_GOODS_RATIO": "Loan amount to goods price",
    "GOODS_PRICE_TO_CREDIT": "Goods price to loan amount",
    "EMPLOYMENT_TO_AGE_RATIO": "Share of life in current job",
    "INCOME_PER_FAMILY_MEMBER": "Income per family member",
    "NAME_EDUCATION_TYPE": "Education",
    "NAME_CONTRACT_TYPE": "Loan type",
    "NAME_FAMILY_STATUS": "Family status",
    "NAME_INCOME_TYPE": "Income type",
    "OCCUPATION_TYPE": "Occupation",
    "ORGANIZATION_TYPE": "Employer type",
    "FLAG_OWN_CAR": "Owns a car",
    "FLAG_OWN_REALTY": "Owns property",
    "FLAG_WORK_PHONE": "Work phone given (1 = yes)",
    "AMT_REQ_CREDIT_BUREAU_YEAR": "Credit bureau enquiries in the past year",
    "DEF_30_CNT_SOCIAL_CIRCLE": "Late payers (30 days) among acquaintances",
    "DEF_60_CNT_SOCIAL_CIRCLE": "Late payers (60 days) among acquaintances",
    "OBS_30_CNT_SOCIAL_CIRCLE": "Acquaintances observed (30 days)",
    "OBS_60_CNT_SOCIAL_CIRCLE": "Acquaintances observed (60 days)",
}

# the same fact recorded in days and in years
SAME_FACT = {"DAYS_BIRTH": "AGE_YEARS", "DAYS_EMPLOYED": "YEARS_EMPLOYED"}

# calculated columns, and what the applicant must supply for them to be real
NEEDS = {
    "AGE_YEARS": ["DAYS_BIRTH"],
    "YEARS_EMPLOYED": ["DAYS_EMPLOYED"],
    "CREDIT_TO_INCOME_RATIO": ["AMT_CREDIT", "AMT_INCOME_TOTAL"],
    "ANNUITY_TO_INCOME_RATIO": ["AMT_ANNUITY", "AMT_INCOME_TOTAL"],
    "CREDIT_TO_GOODS_RATIO": ["AMT_CREDIT", "AMT_GOODS_PRICE"],
    "GOODS_PRICE_TO_CREDIT": ["AMT_GOODS_PRICE", "AMT_CREDIT"],
    "EMPLOYMENT_TO_AGE_RATIO": ["DAYS_EMPLOYED", "DAYS_BIRTH"],
    "INCOME_PER_FAMILY_MEMBER": ["AMT_INCOME_TOTAL", "CNT_FAM_MEMBERS"],
}


def top_factors(model, schema: FeatureSchema, X, features, supplied: dict, top=6) -> dict:
    """Strongest factors for the first row of X, in each direction."""
    contributions = model.predict(X, pred_contrib=True)[0][:-1]  # last is the baseline

    totals, position = {}, 0
    for source, categories in schema.sources.items():
        width = 1 if categories is None else len(categories)
        name = source.removesuffix("_MISSING")  # a score and its flag are one fact
        name = SAME_FACT.get(name, name)
        totals[name] = totals.get(name, 0.0) + float(contributions[position:position + width].sum())
        position += width

    def factor(name):
        # never show a filled-in value as if the applicant had given it
        given = all(supplied.get(n) is not None for n in NEEDS.get(name, [name]) if n in supplied)
        # the unemployed placeholder is filled in too, so it is not a real job length
        if "DAYS_EMPLOYED" in NEEDS.get(name, []) and supplied.get("DAYS_EMPLOYED") == UNEMPLOYED_SENTINEL:
            given = False
        return {
            "feature": name,
            "label": LABELS.get(name, name.replace("_", " ").capitalize()),
            "value": features[name][0] if given and name in features.columns else None,
            "contribution": totals[name],
        }

    ranked = sorted(totals, key=totals.get, reverse=True)
    return {
        "increases_risk": [factor(n) for n in ranked if totals[n] > 0][:top],
        "reduces_risk": [factor(n) for n in reversed(ranked) if totals[n] < 0][:top],
    }
