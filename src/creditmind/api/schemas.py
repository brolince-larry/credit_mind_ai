"""Request validation, generated from the fields the loaded model understands."""
from pydantic import BaseModel, ConfigDict, Field, create_model

REQUIRED = ("AMT_INCOME_TOTAL", "AMT_CREDIT", "DAYS_BIRTH")


def build_application_model(fields: dict[str, type]) -> type[BaseModel]:
    definitions = {
        "SK_ID_CURR": (int, Field(description="Application ID")),
        # not a model input: proof the applicant agreed to this use of their data
        "consent_reference": (str, Field(min_length=1, max_length=100, pattern=r"\S",
                                         description="Reference of the signed consent form")),
    }
    for name, kind in fields.items():
        limits = {}
        if name.startswith(("AMT_", "CNT_")):
            limits["ge"] = 0
        if name == "DAYS_BIRTH":
            limits |= {"lt": 0, "description": "Days before application, negative"}
        if name in REQUIRED:
            definitions[name] = (kind, Field(**limits))
        else:
            definitions[name] = (kind | None, Field(None, **limits))
    return create_model(
        "Application",
        # strict: "5000" is not a number; forbid: misspelt fields are errors
        __config__=ConfigDict(extra="forbid", strict=True, allow_inf_nan=False),
        **definitions,
    )
