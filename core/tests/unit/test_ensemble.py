"""Textbook ensemble weights: hand calculation, leakage, PLR and missing members."""

import math

import pytest

from reliabilitylab.ensemble.rolling import combine_all, combine_rolling
from reliabilitylab.models.base import FitStatus, IntervalForecast, PredStatus
from reliabilitylab.validation.metrics import compute_metrics
from reliabilitylab.validation.rolling import RollingPoint, RollingResult


def _result(preds, actuals, logpdfs=None):
    points = tuple(
        RollingPoint(
            i,
            actuals[i],
            IntervalForecast(i + 1, None, None, PredStatus.OK, point=value),
            False,
            FitStatus.OK,
            None,
            logpdf=None if logpdfs is None else logpdfs[i],
        )
        for i, value in enumerate(preds)
    )
    return RollingResult(points, compute_metrics(actuals, preds), None, {})


def test_hand_calculated_weights():
    """E1: 3 members, 4 steps; weights use only errors before the current step.

    Actual intervals: 10, 20, 30, 40.
    Errors (actual - prediction):
      step 1: A 1,  B -1, C 2   -> D: A 1, B 1, C 4
      step 2: A 2,  B -2, C -1  -> cumulative D: 5, 5, 5
      step 3: A -3, B 3,  C 1   -> cumulative D: 14, 14, 6
    """
    actuals = [10.0, 20.0, 30.0, 40.0]
    results = {
        "A": _result([9.0, 18.0, 33.0, 36.0], actuals),
        "B": _result([11.0, 22.0, 27.0, 44.0], actuals),
        "C": _result([8.0, 21.0, 31.0, 39.0], actuals),
    }
    out = combine_all(results, warmup=0)

    equal = out["ENS-EQ"]
    assert [p.forecast.point for p in equal.points] == pytest.approx(
        [28 / 3, 61 / 3, 91 / 3, 119 / 3]
    )
    assert all(
        p.weights == pytest.approx({"A": 1 / 3, "B": 1 / 3, "C": 1 / 3}) for p in equal.points
    )

    # Step 2: D^-1/2 = 1, 1, 0.5 -> weights 0.4, 0.4, 0.2.
    mse = out["ENS-MSE"]
    assert mse.points[1].weights == pytest.approx({"A": 0.4, "B": 0.4, "C": 0.2})
    assert mse.points[1].forecast.point == pytest.approx(0.4 * 18 + 0.4 * 22 + 0.2 * 21)
    # Step 3: all cumulative D equal -> equal weights.
    assert mse.points[2].weights == pytest.approx({"A": 1 / 3, "B": 1 / 3, "C": 1 / 3})
    assert mse.points[2].forecast.point == pytest.approx(91 / 3)
    # Step 4: D^-1/2 = 1/sqrt(14), 1/sqrt(14), 1/sqrt(6).
    step4 = {name: 1 / math.sqrt(value) for name, value in {"A": 14, "B": 14, "C": 6}.items()}
    total = sum(step4.values())
    expected = {name: value / total for name, value in step4.items()}
    assert mse.points[3].weights == pytest.approx(expected)
    assert mse.points[3].forecast.point == pytest.approx(
        sum(expected[name] * value for name, value in {"A": 36, "B": 44, "C": 39}.items())
    )

    # Step 2: D^-1 = 1, 1, 0.25 -> 4/9, 4/9, 1/9.
    var = out["ENS-VAR"]
    assert var.points[1].weights == pytest.approx({"A": 4 / 9, "B": 4 / 9, "C": 1 / 9})
    assert var.points[1].forecast.point == pytest.approx((4 / 9) * 18 + (4 / 9) * 22 + (1 / 9) * 21)
    # Step 4: D^-1 = 1/14, 1/14, 1/6 -> 3/13, 3/13, 7/13.
    assert var.points[3].weights == pytest.approx({"A": 3 / 13, "B": 3 / 13, "C": 7 / 13})


def test_weights_do_not_use_the_current_actual():
    """E2: changing actual at step k leaves weights/points up to k unchanged."""
    actuals = [10.0, 20.0, 30.0, 40.0, 50.0, 60.0]
    preds = {
        "A": [9.0, 19.0, 28.0, 42.0, 48.0, 61.0],
        "B": [11.0, 21.0, 32.0, 38.0, 52.0, 59.0],
    }
    base = {name: _result(values, actuals) for name, values in preds.items()}
    changed_actuals = [*actuals]
    changed_actuals[3] = 1000.0  # target index 4
    changed = {name: _result(values, changed_actuals) for name, values in preds.items()}

    first = combine_rolling(base, "mse", warmup=0)
    second = combine_rolling(changed, "mse", warmup=0)
    for i in range(4):  # steps 1..4: weights and predictions unchanged
        assert second.points[i].weights == pytest.approx(first.points[i].weights)
        assert second.points[i].forecast.point == pytest.approx(first.points[i].forecast.point)
    # The changed error at index 4 is only visible from step 5 onwards.
    assert second.points[4].weights != pytest.approx(first.points[4].weights)


def test_plr_is_monotone_and_matches_direct_product():
    """E3: the better density gains weight monotonically; log sum equals direct product."""
    actuals = [10.0] * 5
    logpdfs_a = [-1.0, -1.0, -1.0, -1.0, -1.0]
    logpdfs_b = [-2.0, -2.0, -2.0, -2.0, -2.0]
    results = {
        "A": _result([10.0] * 5, actuals, logpdfs_a),
        "B": _result([10.0] * 5, actuals, logpdfs_b),
    }
    plr = combine_rolling(results, "plr", warmup=0)
    weights = [point.weights["A"] for point in plr.points]
    assert weights == sorted(weights)
    assert weights[-1] > weights[0]
    # Step 3 uses two prior observations: e^-2 / (e^-2 + e^-4).
    expected = math.exp(-2) / (math.exp(-2) + math.exp(-4))
    assert weights[2] == pytest.approx(expected)
    assert weights[-1] == pytest.approx(math.exp(-4) / (math.exp(-4) + math.exp(-8)))


def test_missing_member_renormalises_and_is_recorded():
    """E4: a missing member is excluded and the remaining weights sum to one."""
    actuals = [10.0, 20.0, 30.0]
    a = _result([9.0, 18.0, 33.0], actuals)
    b = _result([11.0, 22.0, 27.0], actuals)
    missing = RollingPoint(
        1,
        20.0,
        IntervalForecast(2, None, None, PredStatus.FAILED, reason="missing"),
        False,
        FitStatus.OK,
        None,
    )
    b = RollingResult((b.points[0], missing, b.points[2]), b.metrics, None, {})
    out = combine_rolling({"A": a, "B": b}, "mse", warmup=0)
    assert set(out.points[1].weights) == {"A"}
    assert out.points[1].weights["A"] == pytest.approx(1.0)
    assert out.points[1].members == ("A",)
    assert sum(out.points[1].weights.values()) == pytest.approx(1.0)
    assert out.tuning["ensemble"]["n_steps_partial"] >= 1


def test_plr_warmup_excludes_members_without_density():
    """PLR keeps only density-capable members, warmup included; others are listed."""
    actuals = [10.0, 20.0, 30.0]
    results = {
        "A": _result([9.0, 19.0, 29.0], actuals, [-1.0, -1.0, -1.0]),
        "B": _result([11.0, 21.0, 31.0], actuals, [-2.0, -2.0, -2.0]),
        "C": _result([10.0, 20.0, 30.0], actuals),  # no predictive density
    }
    plr = combine_rolling(results, "plr", warmup=2)
    assert all(set(point.weights) <= {"A", "B"} for point in plr.points)
    assert plr.points[0].weights == pytest.approx({"A": 0.5, "B": 0.5})
    assert plr.tuning["ensemble"]["members"] == ["A", "B"]
    assert plr.tuning["ensemble"]["plr_excluded"] == ["C"]
    assert plr.tuning["ensemble"]["n_steps_partial"] == 0
    equal = combine_rolling(results, "equal", warmup=2)
    assert set(equal.points[0].weights) == {"A", "B", "C"}


def test_errors_are_averaged_over_a_members_own_points():
    """E7: missing points must not shrink a member's D and inflate its weight.

    Actuals are 10, 20, 30, 40. Both members are off by 1 on every point they do
    predict, so their mean squared error is 1 each and the weights must be 0.5/0.5.
    B misses steps 2 and 3, so with a raw sum A would carry 3 and B only 1 and B
    would take 1/(sqrt(1)) versus A's 1/(sqrt(3)) — about 0.63 instead of 0.5.
    """
    actuals = [10.0, 20.0, 30.0, 40.0]
    a = _result([9.0, 19.0, 29.0, 39.0], actuals)
    b = _result([9.0, 19.0, 29.0, 39.0], actuals)
    missing = tuple(
        RollingPoint(
            i,
            actuals[i],
            IntervalForecast(i + 1, None, None, PredStatus.FAILED, reason="missing"),
            False,
            FitStatus.OK,
            None,
        )
        if i in (1, 2)
        else b.points[i]
        for i in range(4)
    )
    b = RollingResult(missing, b.metrics, None, {})

    for method in ("mse", "var"):
        out = combine_rolling({"A": a, "B": b}, method, warmup=0)
        assert out.points[3].weights == pytest.approx({"A": 0.5, "B": 0.5})
        assert out.points[3].forecast.point == pytest.approx(39.0)
        assert out.tuning["ensemble"]["n_steps_partial"] >= 1


def test_unknown_method_and_members_are_rejected():
    results = {"A": _result([9.0, 18.0], [10.0, 20.0])}
    with pytest.raises(ValueError, match="unknown ensemble method"):
        combine_rolling(results, "bogus")
    with pytest.raises(ValueError, match="unknown ensemble members"):
        combine_rolling(results, "equal", members=["ZZ"])
    with pytest.raises(ValueError, match="warmup"):
        combine_rolling(results, "equal", warmup=-1)
