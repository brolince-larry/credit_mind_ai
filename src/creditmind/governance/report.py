"""What the fairness page shows: the test-set audit of the model, and decisions actually made."""

MATERIAL_RATIO = 1.25  # a rule of thumb for "worth looking into", not a legal test
TOO_FEW = 30  # applications in a band before its rates mean much
AGE_BANDS = [("Under 25", 0, 25), ("25 to 34", 25, 35), ("35 to 44", 35, 45), ("45 to 54", 45, 55),
             ("55 to 64", 55, 65), ("65 and over", 65, 200)]
MEASURES = {"false_positive_rate": "wrongly flagged", "false_negative_rate": "defaulters missed"}


def gaps(groups: dict[str, list[dict]]) -> list[dict]:
    """For each attribute and error, the worst-off and best-off group."""
    found = []
    for attribute, rows in groups.items():
        for measure, text in MEASURES.items():
            ordered = sorted(rows, key=lambda row: row[measure])
            if len(ordered) < 2:
                continue
            low, high = ordered[0], ordered[-1]
            ratio = high[measure] / low[measure] if low[measure] else None
            found.append({"attribute": attribute, "measure": text,
                          "highest": {"group": high["group"], "rate": high[measure]},
                          "lowest": {"group": low["group"], "rate": low[measure]},
                          "material": high[measure] > low[measure] * MATERIAL_RATIO})
    return found


def by_age(assessments: list[dict]) -> list[dict]:
    """How applications assessed here have been scored and decided, by age."""
    rows = []
    for label, low, high in AGE_BANDS:
        inside = [a for a in assessments if a["age"] is not None and low <= a["age"] < high]
        scored = [a for a in inside if a["probability"] is not None]
        decided = [a for a in inside if a["decision"] in ("approve", "decline")]
        rows.append({
            "band": label, "applications": len(inside),
            "high_risk_share": sum(a["probability"] >= 0.20 for a in scored) / len(scored) if scored else None,
            "approved_share": sum(a["decision"] == "approve" for a in decided) / len(decided) if decided else None,
            "too_few": len(inside) < TOO_FEW,
        })
    return rows


def overrides(assessments: list[dict]) -> dict:
    flagged = [a for a in assessments if a["status"] == "needs_review" and a["decision"]]
    return {"flagged_and_decided": len(flagged), "approved_anyway": sum(a["decision"] == "approve" for a in flagged)}
