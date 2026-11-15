"""Prequential diagnostics: direction, drift, PLR identities and exclusions (Q1–Q5)."""

import numpy as np
import pytest

from reliabilitylab.validation.prequential import plr, prequential_table, u_plot, y_plot


def _uniform_from_rate(rate: float, n: int, seed: int) -> np.ndarray:
    """u values from a predictor whose rate is ``rate`` while data are Exp(1)."""
    rng = np.random.default_rng(seed)
    x = rng.exponential(1.0, size=n)
    return -np.expm1(-rate * x)


def test_true_distribution_looks_uniform():
    """Q1: scoring Exp(1) data with the true rate passes both KS tests."""
    us = _uniform_from_rate(1.0, 300, seed=1)
    assert u_plot(us).p_value > 0.05
    assert y_plot(us).p_value > 0.05


def test_half_rate_is_optimistic_and_double_rate_is_pessimistic():
    """Q2: predicting longer intervals than reality reads as optimistic."""
    optimistic = u_plot(_uniform_from_rate(0.5, 300, seed=1))
    assert optimistic.direction == "偏乐观"
    assert optimistic.deviation > 0
    assert optimistic.p_value < 0.01

    pessimistic = u_plot(_uniform_from_rate(2.0, 300, seed=1))
    assert pessimistic.direction == "偏悲观"
    assert pessimistic.deviation < 0
    assert pessimistic.p_value < 0.01


def test_drift_is_detected_by_the_y_plot():
    """Q3: optimistic first half, pessimistic second half → y-plot rejects."""
    first = _uniform_from_rate(1 / 3, 150, seed=2)
    second = _uniform_from_rate(3.0, 150, seed=3)
    result = y_plot(np.r_[first, second])
    assert result.p_value < 0.01
    assert result.n == 299  # the last cumulative share is 1 by construction


def test_plr_is_antisymmetric_and_matches_the_likelihood_difference():
    """Q4: PLR(A,B) = −PLR(B,A) and equals the difference of log-likelihood sums."""
    rng = np.random.default_rng(4)
    a = rng.normal(-1.0, 0.2, size=60)
    b = rng.normal(-1.6, 0.2, size=60)
    forward = plr(a, b, names=("A", "B"))
    backward = plr(b, a, names=("B", "A"))
    assert forward.final > 0
    assert forward.final == pytest.approx(-backward.final, abs=1e-12)
    assert forward.final == pytest.approx(float(np.sum(a) - np.sum(b)), abs=1e-9)
    assert forward.direction == "A 更好"


def test_direction_follows_the_larger_one_sided_distance():
    """Direction comes from max(D+, D−); the KS distance is that maximum."""
    values = _uniform_from_rate(1.0, 300, seed=1)
    result = u_plot(values)
    assert result.d == pytest.approx(max(result.d_plus, result.d_minus))
    if result.d_plus > result.d_minus:
        assert result.direction == "偏乐观" and result.deviation > 0
    elif result.d_minus > result.d_plus:
        assert result.direction == "偏悲观" and result.deviation < 0
    else:
        assert result.direction == "无明显偏差" and result.deviation == 0


def test_impossible_values_are_excluded_and_counted():
    """Q5: u = 1 and NaN/invalid entries are dropped, not clipped."""
    values = [0.1, 0.4, 0.7, 1.0, float("nan"), float("inf"), 0.9]
    result = u_plot(values)
    assert result.n == 5  # u = 1 is a legitimate CDF value
    assert result.excluded == 2  # NaN and inf
    # y = −ln(1−u) is infinite at u = 1, so the y-plot drops and counts it too.
    transformed = y_plot(values)
    assert transformed.excluded == 3
    with pytest.raises(ValueError, match="at least three"):
        u_plot([float("nan"), float("nan")])


def test_table_covers_every_model_and_pair():
    """The prequential table and PLR matrix use the recorded u and log densities."""
    result = {
        "A": _fake_result([0.2, 0.3, 0.6, 0.8], [-1.0, -1.1, -0.9, -1.2]),
        "B": _fake_result([0.4, 0.5, 0.7, 0.9], [-1.5, -1.6, -1.4, -1.7]),
    }
    rows, matrix = prequential_table(result)
    assert [row.model for row in rows] == ["A", "B"]
    assert rows[0].log_likelihood == pytest.approx(-4.2)
    assert rows[0].log_lik_steps == 4
    assert matrix[("A", "B")] > 0
    assert matrix[("A", "B")] == pytest.approx(-matrix[("B", "A")], abs=1e-12)


def test_log_likelihood_is_none_without_a_predictive_distribution():
    """BP/SVR/GM11 have no density: the column must read None, not 0."""
    result = {
        "A": _fake_result([0.2, 0.3, 0.6, 0.8], [-1.0, -1.1, -0.9, -1.2]),
        "BP": _fake_result([0.4, 0.5, 0.7, 0.9], [None, None, None, None]),
    }
    rows, _matrix = prequential_table(result)
    by_name = {row.model: row for row in rows}
    assert by_name["BP"].log_likelihood is None
    assert by_name["BP"].log_lik_steps == 0


def test_log_likelihood_sums_over_common_steps_only():
    """Different step sets must not be compared by summing different numbers of terms."""
    result = {
        "A": _fake_result([0.2, 0.3, 0.6, 0.8], [-1.0, -2.0, -3.0, -4.0]),
        "B": _fake_result([0.4, 0.5, 0.7, 0.9], [None, -10.0, None, -20.0]),
    }
    rows, _matrix = prequential_table(result)
    by_name = {row.model: row for row in rows}
    # Common steps are 1 and 3: A = -2 + -4, B = -10 + -20.
    assert by_name["A"].log_lik_steps == 2
    assert by_name["A"].log_likelihood == pytest.approx(-6.0)
    assert by_name["B"].log_likelihood == pytest.approx(-30.0)


def _fake_result(us, logpdfs):
    from reliabilitylab.models.base import FitStatus, IntervalForecast, PredStatus
    from reliabilitylab.validation.metrics import compute_metrics
    from reliabilitylab.validation.rolling import RollingPoint, RollingResult

    points = tuple(
        RollingPoint(
            index,
            1.0,
            IntervalForecast(index + 1, None, None, PredStatus.OK, point=1.0),
            False,
            FitStatus.OK,
            None,
            logpdf=logpdfs[index],
            u=us[index],
        )
        for index in range(len(us))
    )
    return RollingResult(points, compute_metrics([1.0] * len(us), [1.0] * len(us)), None, {})
