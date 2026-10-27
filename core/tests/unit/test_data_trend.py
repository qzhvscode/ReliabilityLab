"""Independent examples and simulations for the trend methods."""

import numpy as np
import pytest
from scipy.optimize import brentq

from reliabilitylab.data.trend import (
    TrendKind,
    arithmetic_mean,
    classify_trend,
    laplace_grouped,
    laplace_intervals,
)


def test_laplace_three_point_hand_calculation():
    # Intervals [1,2,3] give event times [1,3,6]. At k=2:
    # (1-3/2)/(3*sqrt(1/12)) = -1/sqrt(3).
    # At k=3: ((1+3)/2-6/2)/(6*sqrt(1/24)) = -sqrt(2/3).
    np.testing.assert_allclose(laplace_intervals([1, 2, 3]), [-1 / np.sqrt(3), -np.sqrt(2 / 3)])
    # Counts [1,2,1]: at k=2 numerator=2-3/2, denominator=sqrt(3/4).
    # At k=3 numerator=4-4=0.
    np.testing.assert_allclose(laplace_grouped([1, 2, 1]), [1 / np.sqrt(3), 0])
    np.testing.assert_allclose(arithmetic_mean([1, 2, 3]), [1, 1.5, 2])


def test_invalid_and_undefined_prefix():
    with pytest.raises(ValueError):
        laplace_intervals([-1, 2])
    with pytest.raises(ValueError):
        laplace_grouped([1, 0.5])
    assert np.isnan(laplace_intervals([0, 0, 2])[0])
    assert np.isnan(laplace_grouped([0, 0, 2])[0])
    assert classify_trend([np.nan, np.nan], [0, 0, 0]).category is TrendKind.INSUFFICIENT
    with pytest.raises(ValueError):
        classify_trend([1, 2], [1, 2, 3], alpha=2)


def test_growing_nhpp_and_hpp_simulation():
    # Simulate an NHPP with m(t)=a(1-exp(-b*t)), inverse time change.
    rng = np.random.default_rng(14)
    arrival_mass = np.cumsum(rng.exponential(size=120))
    assert arrival_mass[-1] < 160
    times = -np.log1p(-arrival_mass / 160)
    intervals = np.diff(np.r_[0, times])
    assert classify_trend(laplace_intervals(intervals), intervals).category is TrendKind.GROWTH
    rng = np.random.default_rng(20261028)
    stable = 0
    for _ in range(200):
        values = rng.exponential(1, 120)
        stable += classify_trend(laplace_intervals(values), values).category is TrendKind.STABLE
    assert stable >= 170


def test_classification_categories():
    assert classify_trend([0, 0.1, 2.2], [1] * 4).category is TrendKind.DECAY
    assert classify_trend([0, 0.1, 0.2], [1] * 4).category is TrendKind.STABLE


def test_s_shaped_nhpp_simulation():
    # Delayed S NHPP m(t)=400*(1-(1+t)*exp(-t)); invert unit Poisson arrivals.
    rng = np.random.default_rng(3)
    mass = np.cumsum(rng.exponential(size=300))
    times = np.array(
        [brentq(lambda t, m=m: 400 * (1 - (1 + t) * np.exp(-t)) - m, 0, 20) for m in mass]
    )
    x = np.diff(np.r_[0, times])
    verdict = classify_trend(laplace_intervals(x), x)
    assert verdict.category is TrendKind.S_SHAPED
    assert verdict.peak_k >= 10 and verdict.peak_u > verdict.threshold
    assert verdict.segment_u < -verdict.threshold


def test_early_peak_is_not_considered():
    u = np.zeros(29)
    u[3] = 5.0  # k=5, excluded by the k>=10 rule
    verdict = classify_trend(u, [1] * 30)
    assert verdict.category is TrendKind.STABLE
    assert verdict.peak_k == 10 and verdict.segment_u is None


def test_significant_negative_final_is_growth_even_when_early_mean_lower():
    u = np.r_[np.full(15, -4.5), np.full(14, -3.6)]
    assert classify_trend(u, [1] * 30).category is TrendKind.GROWTH


def test_grouped_peak_segment_reproduces_sys1g():
    from reliabilitylab.data.registry import load_dataset

    data = load_dataset("sys1g")
    u = laplace_grouped(data.counts)
    result = classify_trend(u, data.counts, grouped=True)
    assert result.category is TrendKind.S_SHAPED
    assert result.peak_k == 83
    assert result.segment_u == pytest.approx(-1.9639610121239315)
    assert result.segment_u == pytest.approx(laplace_grouped(data.counts[83:])[-1])


def test_undefined_prefix_retains_actual_peak_position():
    x = [0, 0] + [1] * 20
    u = laplace_intervals(x)
    result = classify_trend(u, x)
    assert result.peak_k is not None and result.peak_k >= 10
