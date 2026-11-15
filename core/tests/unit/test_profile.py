"""Profile likelihood: values, endpoints, unbounded ridge and surface (S1–S4)."""

import math

import numpy as np
import pytest

from reliabilitylab.data.contracts import from_failure_times, from_intervals
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.models.go import GO
from reliabilitylab.solvers import default_fit_config
from reliabilitylab.validation.profile import THRESHOLD, go_profile, jm_profile


def _ntds_26():
    return from_intervals(load_dataset("ntds").intervals[:26], unit="days")


def test_profile_matches_the_fit_and_golden_value():
    """S1: ℓ_p(b̂) is the fitted lnL and â matches the E2 golden value."""
    data = _ntds_26()
    fit = GO().fit(data, default_fit_config())
    a, b, _ = go_profile(data)
    assert a.loglik_max == pytest.approx(fit.log_lik, abs=1e-8)
    assert a.mle == pytest.approx(33.993503, abs=1e-5)
    assert b.mle == pytest.approx(0.00579016, abs=1e-8)


def test_endpoints_sit_on_the_threshold():
    """S2: both limits satisfy ℓ_p = ℓ_max − 1.920729."""
    a, b, _ = go_profile(_ntds_26())
    for profile in (a, b):
        for value in (profile.interval.lower_loglik, profile.interval.upper_loglik):
            if value is None:
                continue
            assert value == pytest.approx(profile.loglik_max - THRESHOLD, abs=1e-6)


def test_interval_can_have_no_upper_limit():
    """S3: JM with W/S ≤ (n−1)/2 has no finite MLE, so no upper limit."""
    intervals = np.geomspace(500.0, 1.0, 25)
    data = from_failure_times(np.cumsum(intervals), unit="hours")
    n = data.n
    total = float(data.intervals.sum())
    weighted = float(np.dot(np.arange(n, dtype=float), data.intervals))
    assert weighted / total <= (n - 1) / 2  # the documented criterion

    profile = jm_profile(data)
    assert profile.mle is None
    assert profile.interval.upper is None
    assert profile.interval.lower is None
    assert "上限不存在" in profile.interval.note


def test_surface_column_max_matches_profile():
    """S4: maximising over a at fixed b reproduces the b profile."""
    a, b, surface = go_profile(_ntds_26())
    assert surface.a_values and surface.b_values
    # Compare at the grid column closest to the MLE b, where the grid is finest.
    b_grid = np.asarray(surface.b_values)
    index = int(np.argmin(np.abs(np.log(b_grid / b.mle))))
    column_max = max(surface.delta[index])  # rows are b, columns are a
    curve = np.asarray(b.curve.loglik)
    nearest = int(np.argmin(np.abs(np.log(np.asarray(b.curve.values) / b_grid[index]))))
    from_curve = curve[nearest] - b.loglik_max
    assert column_max == pytest.approx(from_curve, abs=0.05)


def test_go_wald_and_profile_differ_in_shape():
    """The profile interval is asymmetric; Wald is symmetric by construction."""
    a, _, _ = go_profile(_ntds_26())
    assert a.mle is not None and a.wald_lower is not None and a.wald_upper is not None
    assert a.mle - a.wald_lower == pytest.approx(a.wald_upper - a.mle, rel=1e-9)
    assert a.interval.upper is not None
    upper_span = a.interval.upper - a.mle
    lower_span = a.mle - a.interval.lower
    assert upper_span > 2 * lower_span


def test_curve_stays_finite_when_the_fit_fails(monkeypatch):
    """S5: a failed GO fit used to produce 121 NaN points.

    The profile is one-dimensional once ``a`` is eliminated, so it can be located
    without the two-dimensional optimiser; the note must say where the MLE came from.
    """
    from reliabilitylab.models.base import FitResult, FitStatus

    data = _ntds_26()

    def failing(self, *args, **kwargs):
        return FitResult(
            "GO",
            {},
            None,
            float("nan"),
            float("nan"),
            data.n,
            FitStatus.FAILED,
            ("构造：拟合失败",),
            "",
            0.0,
        )

    monkeypatch.setattr("reliabilitylab.validation.profile.GO.fit", failing)
    a, b, surface = go_profile(data)
    for profile in (a, b):
        assert len(profile.curve.values) == 121
        assert all(math.isfinite(value) for value in profile.curve.values)
        assert all(math.isfinite(value) for value in profile.curve.loglik)
        assert profile.mle is not None and math.isfinite(profile.mle)
        assert any("一维有界搜索" in note for note in profile.notes)
        assert profile.interval.lower is not None
    assert surface.mle is not None


def test_hpp_data_reports_a_boundary_supremum():
    """S6: no trend → GO degenerates to HPP; the boundary is not a point estimate."""
    rng = np.random.default_rng(0)
    data = from_failure_times(np.cumsum(rng.exponential(10.0, size=60)), unit="h")
    a, b, surface = go_profile(data)
    assert a.mle is None and b.mle is None
    assert any("边界" in note and "齐次泊松" in note for note in a.notes)
    assert a.interval.upper is None  # ridge along a
    assert b.interval.lower == 0.0  # the boundary itself, not a root
    assert b.interval.upper is not None
    assert surface.mle is None and "边界" in surface.note
    for profile in (a, b):
        assert all(math.isfinite(value) for value in profile.curve.loglik)


def test_jm_interval_note_follows_the_branch():
    """S7: the interval note must agree with the branch that was actually taken."""
    profile = jm_profile(load_dataset("sys3"))
    if profile.mle is None:
        if any("单调上升" in note for note in profile.notes):
            assert "单调上升" in profile.interval.note
        else:
            assert "拟合状态" in profile.interval.note
            assert "单调上升" not in profile.interval.note


def test_grouped_data_is_rejected():
    from reliabilitylab.data.registry import load_dataset as load

    with pytest.raises(ValueError, match="event"):
        go_profile(load("tohma"))


def test_threshold_is_the_chi_square_half_point():
    assert THRESHOLD == pytest.approx(1.920729, abs=1e-6)
    assert math.isfinite(THRESHOLD)
