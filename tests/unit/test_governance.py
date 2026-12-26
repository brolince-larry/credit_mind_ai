"""Fairness page calculations."""
from creditmind.governance import report


def row(group, wrongly, missed):
    return {"group": group, "false_positive_rate": wrongly, "false_negative_rate": missed}


def test_gaps_name_the_worst_and_best_group():
    found = report.gaps({"gender": [row("Women", 0.07, 0.70), row("Men", 0.11, 0.62)]})
    assert found[0]["highest"]["group"] == "Men" and found[0]["material"]
    assert found[1]["highest"]["group"] == "Women" and not found[1]["material"]  # 70 against 62
    assert report.gaps({"age": [row("Under 25", 0.1, 0.5)]}) == []


def assessment(age, probability=0.05, decision=None, status="no_policy_issues"):
    return {"age": age, "probability": probability, "decision": decision, "status": status}


def test_decisions_by_age_and_overrides():
    found = report.by_age([assessment(22, 0.3, "approve"), assessment(24, 0.05, "decline"),
                           assessment(24, None, "refer"), assessment(None)])
    young = found[0]
    assert (young["applications"], young["high_risk_share"], young["approved_share"]) == (3, 0.5, 0.5)
    assert young["too_few"] and found[1]["approved_share"] is None
    flagged = [assessment(30, 0.3, "approve", "needs_review"), assessment(30, 0.3, "decline", "needs_review"),
               assessment(30, 0.3, None, "needs_review")]
    assert report.overrides(flagged) == {"flagged_and_decided": 2, "approved_anyway": 1}
