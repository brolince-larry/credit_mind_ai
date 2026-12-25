"""Do recent applications still look like the ones the model was tested on?

Uses the Population Stability Index (PSI): 0 means identical distributions.
The 0.10 and 0.25 levels are a common industry rule of thumb, not a standard.
Only shares per group are stored, never applicant records.
"""
from collections import Counter

import numpy as np

WATCH, INVESTIGATE = 0.10, 0.25
# below this many records, chance alone can look like drift
MIN_RECORDS = 300
# categories rarer than this are pooled, or small samples raise false alarms
RARE_SHARE = 0.02
MISSING, OTHER = "(missing)", "(other)"
SCORE = "probability_of_default"


def _bin_numbers(values, edges) -> list[float]:
    present = np.array([v for v in values if v is not None], dtype=float)
    present = present[~np.isnan(present)]
    counts = np.bincount(np.searchsorted(edges, present, side="right"), minlength=len(edges) + 1)
    return (np.append(counts, len(values) - len(present)) / len(values)).tolist()


def _bin_categories(values, categories) -> list[float]:
    counts = Counter(
        MISSING if v is None else v if v in categories else OTHER for v in values
    )
    return [counts[name] / len(values) for name in [*categories, OTHER, MISSING]]


def describe_numbers(values) -> dict:
    present = np.array([v for v in values if v is not None], dtype=float)
    present = present[~np.isnan(present)]
    # deciles; repeated values (flags, counts) collapse into fewer bins
    edges = np.unique(np.quantile(present, np.linspace(0.1, 0.9, 9))) if len(present) else np.array([])
    return {"kind": "number", "edges": edges.tolist(), "shares": _bin_numbers(values, edges)}


def describe_categories(values) -> dict:
    counts = Counter(v for v in values if v is not None)
    categories = sorted(k for k, n in counts.items() if n / len(values) >= RARE_SHARE)
    return {"kind": "text", "categories": categories,
            "shares": _bin_categories(values, categories)}


def shares_of(profile: dict, values) -> list[float]:
    if profile["kind"] == "number":
        return _bin_numbers(values, profile["edges"])
    return _bin_categories(values, profile["categories"])


def psi(expected, actual, floor: float = 1e-4) -> float:
    e = np.clip(expected, floor, None)
    a = np.clip(actual, floor, None)
    return float(np.sum((a - e) * np.log(a / e)))


def level(value: float) -> str:
    return "investigate" if value >= INVESTIGATE else "watch" if value >= WATCH else "stable"


def build_reference(rows: list[dict], probabilities, fields: dict[str, type], model_version: str) -> dict:
    profiles = {
        name: (describe_numbers if kind is float else describe_categories)([r.get(name) for r in rows])
        for name, kind in fields.items() if name != "SK_ID_CURR"
    }
    return {"model_version": model_version, "applications": len(rows), "fields": profiles,
            "score": describe_numbers(list(probabilities))}


def measure_drift(reference: dict, records: list[dict]) -> list[dict]:
    """records are {"inputs": ..., "result": ...}; returns the most shifted first."""
    scores = [r["result"]["model"][SCORE] for r in records if r["result"].get("model")]
    columns = {name: [r["inputs"].get(name) for r in records] for name in reference["fields"]}
    measured = [(name, reference["fields"][name], values) for name, values in columns.items()]
    if scores:
        measured.append((SCORE, reference["score"], scores))

    rows = []
    for name, profile, values in measured:
        now = shares_of(profile, values)
        value = psi(profile["shares"], now)
        rows.append({"name": name, "psi": value, "level": level(value),
                     "missing_then": profile["shares"][-1], "missing_now": now[-1]})
    return sorted(rows, key=lambda r: r["psi"], reverse=True)


def measure_decisions(records: list[dict]) -> dict:
    """How the tool and the loan officers are behaving; needs no reference."""
    total = len(records)
    if not total:
        return {}
    flagged = Counter(
        c["check"] for r in records for c in r["result"].get("checks", []) if c["status"] != "pass"
    )
    needs_review = [r for r in records if r["result"]["status"] == "needs_review"]
    decided = Counter(r["decision"] for r in records if r.get("decision"))
    return {
        "needs_review_share": len(needs_review) / total,
        "no_score_share": sum(not r["result"].get("model") for r in records) / total,
        "flagged_share": {name: n / total for name, n in sorted(flagged.items())},
        "decisions": dict(decided),
        "approved_despite_review": sum(r.get("decision") == "approve" for r in needs_review),
    }


def report(reference: dict, records: list[dict]) -> dict:
    enough = len(records) >= MIN_RECORDS
    drift = measure_drift(reference, records) if enough else []
    levels = {row["level"] for row in drift}
    status = ("not_enough_data" if not enough
              else next((x for x in ("investigate", "watch") if x in levels), "stable"))
    return {"model_version": reference["model_version"], "records": len(records),
            "status": status, "drift": drift, "behaviour": measure_decisions(records)}
