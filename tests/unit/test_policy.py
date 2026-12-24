from pathlib import Path

import pytest

from creditmind.policy.engine import CANNOT_ASSESS, PASS, REVIEW, Policy, check_model_risk, run_checks

CONFIG = Path(__file__).resolve().parents[2] / "config" / "lending_policy.toml"

GOOD = {
    "AMT_INCOME_TOTAL": 100_000.0, "AMT_ANNUITY": 20_000.0, "AMT_CREDIT": 300_000.0,
    "AMT_GOODS_PRICE": 280_000.0, "DAYS_BIRTH": -12_000,
    "EXT_SOURCE_1": 0.5, "EXT_SOURCE_2": 0.5, "EXT_SOURCE_3": None,
}


@pytest.fixture
def policy():
    return Policy("test", False, {
        "max_instalment_to_income": 0.35, "max_credit_to_income": 8.0,
        "max_credit_to_goods": 1.3, "min_age": 18, "min_external_scores": 2,
        "max_probability_of_default": 0.20,
    })


def statuses(application, policy):
    return {c.check: c.status for c in run_checks(application, policy)}


def test_shipped_policy_file_loads_and_is_marked_as_example():
    assert Policy.load(CONFIG).example is True


def test_affordable_application_passes_everything(policy):
    assert set(statuses(GOOD, policy).values()) == {PASS}


@pytest.mark.parametrize("change, check", [
    ({"AMT_ANNUITY": 36_000.0}, "instalment_to_income"),
    ({"AMT_CREDIT": 900_000.0}, "credit_to_income"),
    ({"AMT_GOODS_PRICE": 200_000.0}, "credit_to_goods"),
    ({"DAYS_BIRTH": -6_000}, "minimum_age"),
    ({"EXT_SOURCE_2": None}, "credit_information"),
])
def test_breaking_a_limit_asks_for_review(policy, change, check):
    assert statuses(GOOD | change, policy)[check] == REVIEW


def test_a_value_exactly_on_the_limit_passes(policy):
    assert statuses(GOOD | {"AMT_ANNUITY": 35_000.0}, policy)["instalment_to_income"] == PASS


@pytest.mark.parametrize("change", [
    {"AMT_ANNUITY": None}, {"AMT_ANNUITY": -1.0}, {"AMT_INCOME_TOTAL": 0.0},
])
def test_missing_or_invalid_data_is_never_a_pass(policy, change):
    assert statuses(GOOD | change, policy)["instalment_to_income"] == CANNOT_ASSESS


def test_misspelt_limit_is_rejected(tmp_path):
    bad = tmp_path / "policy.toml"
    bad.write_text(CONFIG.read_text(encoding="utf-8").replace("min_age", "mininum_age"), encoding="utf-8")
    with pytest.raises(ValueError, match="Policy limits"):
        Policy.load(bad)


@pytest.mark.parametrize("probability, expected", [(0.20, PASS), (0.21, REVIEW), (None, CANNOT_ASSESS)])
def test_model_risk_threshold(policy, probability, expected):
    assert check_model_risk(probability, policy).status == expected
