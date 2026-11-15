"""ARIMA checks (textbook 6.2.1). The textbook's ARMA(1,1) example data (160 groups,
p103) are not printed in the book, so simulations with known structure are used."""

import numpy as np
import pytest

from reliabilitylab.data.contracts import from_failure_times, from_intervals
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.models.arima import ARIMA
from reliabilitylab.models.base import FitStatus, PredStatus
from reliabilitylab.solvers import default_fit_config


def _ar1(n, phi, seed=0, burn=20):
    rng = np.random.default_rng(seed)
    e = rng.normal(size=n + burn)
    x = np.zeros(n + burn)
    for i in range(1, n + burn):
        x[i] = phi * x[i - 1] + e[i]
    return x[burn:] + 10  # 平移为正值，模拟失效间隔


def test_a1_ar1_recovered():
    model = ARIMA()
    result = model.fit(from_intervals(_ar1(500, 0.6), unit="h"), default_fit_config())
    assert result.status is FitStatus.OK
    assert result.params["d"] == 0 and result.params["p"] >= 1
    assert result.params["coef_ar.L1"] == pytest.approx(0.6, abs=0.1)
    # AIC 最小的候选未必收敛；选中的是「已收敛候选里 AIC 最小」的那个。
    converged = [item for item in model.candidates if item.converged]
    pool = converged or list(model.candidates)
    assert result.params["aic"] == min(item.aic for item in pool)


def test_a2_random_walk_needs_one_difference():
    rng = np.random.default_rng(1)
    walk = np.cumsum(rng.normal(size=300))
    result = ARIMA().fit(from_intervals(walk - walk.min() + 1, unit="h"), default_fit_config())
    assert result.params["d"] == 1


def test_a3_white_noise():
    # AIC 在纯噪声上容易选出多余的 MA 项（本例选中 (0,0,3)），这是 AIC 的已知倾向；
    # SC（BIC）对参数个数惩罚更强，选中 (0,0)。两者不一致时按课件取 AIC，并在 warnings 中注明。
    rng = np.random.default_rng(0)
    model = ARIMA()
    result = model.fit(from_intervals(rng.normal(size=300) + 10, unit="h"), default_fit_config())
    assert result.params["d"] == 0
    by_bic = min(model.candidates, key=lambda c: c.bic)
    assert (by_bic.p, by_bic.q) == (0, 0)
    assert result.params["ljungbox_p"] > 0.05
    if (result.params["p"], result.params["q"]) != (0, 0):
        assert any("SC 选" in w for w in result.warnings)


def test_a5_predict_next_keeps_parameters_frozen():
    model = ARIMA(max_p=1, max_q=1)
    series = _ar1(120, 0.5, seed=3)
    model.fit(from_intervals(series[:100], unit="h"), default_fit_config())
    before = dict(model.fit_result.params)
    f = model.predict_next(from_intervals(series[:110], unit="h"))
    assert f.status is PredStatus.OK and f.basis == "regression_point" and f.index == 111
    assert model.fit_result.params == before
    assert model.predict(0) == []
    steps = model.predict(3)
    assert [s.index for s in steps] == [101, 102, 103]
    assert {s.basis for s in steps} == {"recursive_point"}


def test_short_series_fails_explicitly():
    result = ARIMA().fit(from_intervals(np.arange(1.0, 11.0), unit="h"), default_fit_config())
    assert result.status is FitStatus.FAILED and not result.params


def test_a6_sys1_holdout_window_runs():
    data = load_dataset("sys1")
    model = ARIMA()
    result = model.fit(from_failure_times(data.times[:100], unit=data.unit), default_fit_config())
    assert result.status in (FitStatus.OK, FitStatus.NOT_CONVERGED)
    for key in ("p", "d", "q", "aic", "adf_p", "runs_z", "ljungbox_p"):
        assert np.isfinite(result.params[key])


def test_order_selection_never_prefers_an_unconverged_fit():
    """A smaller AIC from a non-converged fit is not a comparable AIC."""
    from reliabilitylab.models.arima import Candidate, _select_best

    items = [
        Candidate(2, 1, 10.0, 20.0, False),
        Candidate(1, 0, 12.0, 18.0, True),
    ]
    best, by_bic, any_converged = _select_best(items)
    assert (best.p, best.q) == (1, 0)
    assert (by_bic.p, by_bic.q) == (1, 0)
    assert any_converged is True

    all_bad = [
        Candidate(2, 1, 10.0, 20.0, False),
        Candidate(1, 0, 12.0, 18.0, False),
    ]
    best, _by_bic, any_converged = _select_best(all_bad)
    assert (best.p, best.q) == (2, 1)  # 全都不收敛时退回 AIC 最小值
    assert any_converged is False


def test_geometric_decay_series_is_reported_as_converged():
    """Regression: this series used to converge on Windows and not on Linux.

    The default optimiser reports ConvergenceWarning on near-deterministic decay;
    the Nelder-Mead retry must recover a converged fit instead of demoting ARIMA.
    """
    intervals = np.geomspace(500.0, 1.0, 40)
    result = ARIMA().fit(from_intervals(intervals, unit="h"), default_fit_config())
    assert result.status is FitStatus.OK, result.warnings
