import pytest

from creditmind.decision.assessment import DEFAULT_MODEL, AssessmentService
from creditmind.models.default_prediction.schema import SOCIAL_CIRCLE_COLUMNS
from creditmind.policy.engine import Policy
from creditmind.scoring.service import ScoringService

LIMITS = {
    "max_instalment_to_income": 0.35, "max_credit_to_income": 8.0,
    "max_credit_to_goods": 1.3, "min_age": 18, "min_external_scores": 2,
    "max_probability_of_default": 0.20,
}


class StubScoring:
    def __init__(self, error=None, probability=0.05):
        self.error = error
        self.probability = probability

    def score(self, application):
        if self.error:
            raise ValueError(self.error)
        return {"probability_of_default": self.probability, "calibrated": True, "warnings": []}


    def explain(self, application):
        return {"increases_risk": [], "reduces_risk": []}


@pytest.fixture
def application(raw_applications):
    return raw_applications.row(0, named=True) | {"EXT_SOURCE_1": 0.5}


def assess(application, scoring=None, example=False):
    return AssessmentService(scoring or StubScoring(), Policy("test", example, LIMITS)).assess(application)


def test_high_model_risk_never_becomes_an_automatic_rejection(application):
    result = assess(application, StubScoring(probability=0.9))
    assert result["status"] == "needs_review"
    assert result["checks"][-1]["status"] == "review"


def test_low_risk_application_with_no_breaches_is_clear(application):
    assert assess(application)["status"] == "no_policy_issues"


def test_failed_check_needs_review(application):
    assert assess(application | {"AMT_ANNUITY": 90_000.0})["status"] == "needs_review"


def test_unscorable_application_still_gets_its_checks(application):
    result = assess(application, StubScoring("income needs manual review"))
    assert result["model"] is None
    assert result["status"] == "needs_review"
    assert len(result["checks"]) == 6
    assert result["checks"][-1]["status"] == "cannot_assess"
    assert "No model score" in result["warnings"][0]


def test_example_policy_is_declared(application):
    assert "examples" in assess(application, example=True)["warnings"][0]


def test_too_few_credit_scores_marks_the_model_score_unreliable(application):
    sparse = application | {"EXT_SOURCE_1": None, "EXT_SOURCE_2": None}
    assert any("unreliable" in w for w in assess(sparse)["warnings"])
    assert not any("unreliable" in w for w in assess(application)["warnings"])


@pytest.mark.skipif(not (DEFAULT_MODEL / "model.pkl").is_file(), reason="model not trained")
def test_default_model_asks_for_neither_gender_nor_acquaintances():
    fields = ScoringService.load_bundle(DEFAULT_MODEL).input_fields()
    assert not {"CODE_GENDER", *SOCIAL_CIRCLE_COLUMNS} & set(fields)
