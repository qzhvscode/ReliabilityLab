import math

import pytest

from reliabilitylab.validation.metrics import compute_metrics


def test_hand_calculation():
    result = compute_metrics([1, 2, 4], [2, 2, 2])
    assert result.mae == pytest.approx(1)
    assert result.ae == pytest.approx(0.5)
    assert result.mspe == pytest.approx(math.sqrt(1.25) / 3)
    assert result.rmse == pytest.approx(math.sqrt(5 / 3))
    assert result.r2 == pytest.approx(1 - 5 / (14 / 3))


@pytest.mark.parametrize(
    "prediction,expected",
    [
        ([67.5691, 61.1801, 63.0292, 14.2001], 1.3388),
        ([67.1329, 69.6244, 63.0309, 28.7061], 1.7880),
        ([28.44, 34.87, 45.05, 63.63], 2.4388),
        ([29.32, 31.62, 34.10, 36.78], 1.4796),
        ([22.81, 37.96, 49.98, 53.62], 2.2632),
    ],
)
def test_table_64_ae(prediction, expected):
    # 教材 p106 表6.4，勘误 E1/E5：第28项为47，只计算27–30项。
    assert compute_metrics([87, 47, 12, 9], prediction).ae == pytest.approx(expected, abs=5e-5)


def test_missing_and_zero():
    r = compute_metrics([0, 1, 2], [3, None, 3])
    assert (r.n_total, r.n_used, r.n_missing_pred, r.n_ae_undefined) == (3, 2, 1, 1)
    assert r.ae == pytest.approx(0.5)
    assert r.mspe == pytest.approx(0.5)
    with pytest.raises(ValueError):
        compute_metrics([1], [float("nan")])


def test_length_mismatch():
    with pytest.raises(ValueError):
        compute_metrics([1, 2], [1])


def test_all_missing():
    r = compute_metrics([0, 2], [None, None])
    assert (r.mae, r.ae, r.mspe, r.rmse, r.r2) == (None,) * 5
    assert r.n_used == 0 and r.n_missing_pred == 2


@pytest.mark.parametrize("actual,predicted", [([2], [1]), ([2, 2], [1, 3])])
def test_r2_undefined(actual, predicted):
    r = compute_metrics(actual, predicted)
    assert r.r2 is None
    assert all(v is not None for v in (r.mae, r.ae, r.mspe, r.rmse))
