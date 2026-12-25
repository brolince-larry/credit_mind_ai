import numpy as np

from creditmind.monitoring import drift

FIELDS = {"SK_ID_CURR": float, "income": float, "job": str}


def rows(n=2000, scale=1.0, jobs=("driver", "manager"), seed=0):
    rng = np.random.default_rng(seed)
    return [{"SK_ID_CURR": i, "income": float(rng.normal(100, 20) * scale),
             "job": jobs[rng.integers(len(jobs))]} for i in range(n)]


def reference(sample=None):
    sample = sample or rows()
    return drift.build_reference(sample, np.linspace(0, 0.5, len(sample)), FIELDS, "m@1")


def records(inputs, status="no_policy_issues", probability=None, decision=None):
    scores = np.linspace(0, 0.5, len(inputs)) if probability is None else [probability] * len(inputs)
    return [{"inputs": row, "decision": decision,
             "result": {"status": status, "checks": [], "model": {"probability_of_default": float(p)}}}
            for row, p in zip(inputs, scores)]


def by_name(result):
    return {row["name"]: row for row in result["drift"]}


def test_same_population_is_stable():
    result = drift.report(reference(), records(rows(seed=1)))
    assert result["status"] == "stable"
    assert "SK_ID_CURR" not in by_name(result)


def test_shifted_numbers_and_scores_are_found():
    result = drift.report(reference(), records(rows(scale=0.6), probability=0.45))
    assert result["status"] == "investigate"
    assert by_name(result)["income"]["level"] == "investigate"
    assert by_name(result)[drift.SCORE]["level"] == "investigate"
    assert by_name(result)["job"]["level"] == "stable"


def test_new_category_and_new_gaps_are_found():
    changed = [row | {"job": "astronaut", "income": None} for row in rows()]
    measured = by_name(drift.report(reference(), records(changed)))
    assert measured["job"]["level"] == "investigate"
    assert (measured["income"]["missing_then"], measured["income"]["missing_now"]) == (0.0, 1.0)


def test_rare_categories_are_pooled():
    sample = rows(995) + [{"job": f"rare-{i}", "income": 1.0} for i in range(5)]
    assert reference(sample)["fields"]["job"]["categories"] == ["driver", "manager"]


def test_small_samples_give_no_drift_verdict():
    result = drift.report(reference(), records(rows(drift.MIN_RECORDS - 1, scale=0.1)))
    assert result["status"] == "not_enough_data"
    assert result["drift"] == []
    assert result["behaviour"]["needs_review_share"] == 0


def test_overrides_are_counted():
    result = drift.report(reference(), records(rows(10), status="needs_review", decision="approve"))
    assert result["behaviour"]["approved_despite_review"] == 10
    assert result["behaviour"]["decisions"] == {"approve": 10}
