"""Independent examples and simulations for the trend methods."""

import numpy as np
import pytest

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
    assert classify_trend([np.nan, np.nan]).category is TrendKind.INSUFFICIENT
    with pytest.raises(ValueError):
        classify_trend([1, 2], alpha=2)


def test_growing_nhpp_and_hpp_simulation():
    # Simulate an NHPP with m(t)=a(1-exp(-b*t)), inverse time change.
    rng = np.random.default_rng(14)
    arrival_mass = np.cumsum(rng.exponential(size=120))
    assert arrival_mass[-1] < 160
    times = -np.log1p(-arrival_mass / 160)
    intervals = np.diff(np.r_[0, times])
    assert classify_trend(laplace_intervals(intervals)).category is TrendKind.GROWTH
    rng = np.random.default_rng(20261028)
    stable = sum(
        classify_trend(laplace_intervals(rng.exponential(1, 120))).category is TrendKind.STABLE
        for _ in range(200)
    )
    assert stable >= 170


def test_classification_categories():
    assert classify_trend([0, 0.1, 2.2]).category is TrendKind.DECAY
    assert classify_trend([0, 2.2, 0, -2.2]).category is TrendKind.S_SHAPED
    assert classify_trend([0, 0.1, 0.2]).category is TrendKind.STABLE
