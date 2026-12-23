import numpy as np
import pytest

from creditmind.models.calibration.calibrator import Calibrator, choose_method
from creditmind.models.default_prediction.splits import four_way_split
from creditmind.models.evaluation.metrics import expected_calibration_error, reliability_table


@pytest.fixture
def overconfident():
    """Scores that are twice as high as the true default rate."""
    rng = np.random.default_rng(0)
    raw = rng.uniform(0.01, 0.8, 20_000)
    return raw, (rng.random(20_000) < raw / 2).astype(int)


def test_split_parts_are_disjoint_and_complete():
    y = np.array([0] * 920 + [1] * 80)
    parts = four_way_split(y)
    everything = np.concatenate(list(parts.values()))
    assert sorted(everything.tolist()) == list(range(1000))
    assert {k: len(v) for k, v in parts.items()} == {"train": 600, "stop": 100, "calibration": 150, "test": 150}
    assert y[parts["test"]].mean() == pytest.approx(0.08)


@pytest.mark.parametrize("method", ["sigmoid", "isotonic"])
def test_calibration_reduces_error_and_keeps_ranking(overconfident, method):
    raw, y = overconfident
    calibrated = Calibrator.fit(raw, y, method).predict(raw)
    assert expected_calibration_error(y, calibrated) < expected_calibration_error(y, raw) / 3
    assert np.all(np.diff(calibrated[np.argsort(raw)]) >= -1e-12)


@pytest.mark.parametrize("method", ["sigmoid", "isotonic"])
def test_calibrator_survives_save_and_load(overconfident, method, tmp_path):
    raw, y = overconfident
    calibrator = Calibrator.fit(raw, y, method)
    calibrator.save(tmp_path / "c.json")
    assert np.allclose(Calibrator.load(tmp_path / "c.json").predict(raw), calibrator.predict(raw))


def test_method_choice_returns_the_lowest_score(overconfident):
    method, scores = choose_method(*overconfident)
    assert scores[method] == min(scores.values())


def test_reliability_table_groups_by_risk():
    table = reliability_table([0, 0, 1, 1], [0.9, 0.1, 0.8, 0.2], bins=2)
    assert table["observed_default_rate"].tolist() == [0.5, 0.5]
    assert table["mean_predicted"].tolist() == pytest.approx([0.15, 0.85])
