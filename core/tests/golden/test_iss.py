"""ISS golden checks (textbook 5.1.4, pp.89–90).

Reference values were computed independently by profiling a = n / F(T) and minimising
over (ln b, ln β) with Nelder–Mead, then confirmed by a direct 3-D optimisation.
"""

import numpy as np
import pytest

from reliabilitylab.data.contracts import from_failure_times, from_intervals
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.models.base import FitStatus, PredStatus
from reliabilitylab.models.go import GO
from reliabilitylab.models.iss import ISS
from reliabilitylab.solvers import default_fit_config


def _ntds26():
    return from_intervals(load_dataset("ntds").intervals[:26], unit="days")


@pytest.mark.parametrize(
    "name,expected,ll,rel",
    [
        ("ntds26", {"a": 27.217075, "b": 0.017617425, "beta": 2.7825985}, -82.071018, 1e-5),
        ("tohma", {"a": 482.021371, "b": 0.070210484, "beta": 4.1460533}, -317.927272, 1e-5),
        ("sys1g", {"a": 153.350492, "b": 0.061858716, "beta": 47.267725}, -172.656505, 1e-4),
    ],
)
def test_iss_interior_fits(name, expected, ll, rel):
    # I1 NTDS 前 26 点；I2 tohma 分组；I3 sys1g 分组（GO 在 sys1g 上不可识别）。
    data = _ntds26() if name == "ntds26" else load_dataset(name)
    result = ISS().fit(data, default_fit_config())
    assert result.status is FitStatus.OK
    for key, value in expected.items():
        assert result.params[key] == pytest.approx(value, rel=rel)
    assert result.log_lik == pytest.approx(ll, rel=rel)
    assert result.std_err is not None


def test_iss_reduces_to_go_on_sys1():
    # I4：sys1 为增长型数据，β 贴下界，ISS 退化为 GO。
    result = ISS().fit(load_dataset("sys1"), default_fit_config())
    assert result.status is FitStatus.AT_BOUNDARY
    assert result.params["beta"] <= 1e-6
    assert result.params["a"] == pytest.approx(141.9331, rel=1e-4)
    assert result.params["b"] == pytest.approx(3.48084e-5, rel=1e-4)
    assert result.log_lik == pytest.approx(-975.3637, rel=1e-4)
    assert any("退化为 GO" in w for w in result.warnings)


@pytest.mark.parametrize(
    "name,iss_aic,go_aic",
    [("tohma", 641.8545, 723.7554), ("ntds26", 170.1420, 169.3803)],
)
def test_aic_comparison_follows_trend(name, iss_aic, go_aic):
    # I5：S 型的 tohma 上 ISS 明显优于 GO；增长型的 NTDS 上 GO 略优。
    data = _ntds26() if name == "ntds26" else load_dataset(name)
    iss = ISS().fit(data, default_fit_config())
    go = GO().fit(data, default_fit_config())
    assert iss.aic == pytest.approx(iss_aic, abs=0.01)
    assert go.aic == pytest.approx(go_aic, abs=0.01)
    assert (iss.aic < go.aic) == (name == "tohma")


def test_accelerating_failures_not_identifiable():
    # 间隔持续缩短：拐点尚未出现，参数不可辨识，不得输出参数。
    data = from_failure_times(np.cumsum(np.linspace(10, 0.5, 40)), unit="hours")
    result = ISS().fit(data, default_fit_config())
    assert result.status is FitStatus.NOT_IDENTIFIABLE
    assert not result.params


def test_iss_predictions():
    model = ISS()
    data = _ntds26()
    assert model.predict_next(data).status is PredStatus.NOT_FITTED
    model.fit(data, default_fit_config())
    p = model.fit_result.params
    # 逆均值函数与均值函数互逆。
    for count in (1.0, 10.0, 26.0):
        assert model.mean_value(model.inverse_mean(count)) == pytest.approx(count, rel=1e-10)
    assert model.inverse_mean(p["a"]) is None
    # 强度是均值函数的导数。
    h = 1e-4
    numeric = (model.mean_value(100 + h) - model.mean_value(100 - h)) / (2 * h)
    assert model.intensity(100) == pytest.approx(numeric, rel=1e-6)
    forecast = model.predict_next(data)
    assert forecast.status is PredStatus.OK and forecast.mean is None
    t = float(data.times[-1])
    assert model.mean_value(t + forecast.median) - model.mean_value(t) == pytest.approx(
        np.log(2), rel=1e-10
    )
    steps = model.predict(3)
    assert [f.basis for f in steps] == ["expected_path"] * 3


class _AbnormalAtBound:
    """Wraps MLESolver and reports an abnormal line-search stop, optionally off-optimum."""

    def __init__(self, scale_a: float = 1.0):
        from reliabilitylab.solvers.mle import MLESolver

        self.inner, self.scale_a = MLESolver(), scale_a

    def solve(self, problem):
        from dataclasses import replace

        r = self.inner.solve(problem)
        x = r.x.copy()
        x[0] *= self.scale_a
        return replace(r, x=x, fun=problem.neg_log_lik(x), converged=False, message="ABNORMAL: ")


def test_abnormal_stop_at_beta_bound_is_verified_by_kkt():
    from reliabilitylab.models.base import FitConfig

    data = load_dataset("sys1")
    ok = ISS().fit(data, FitConfig(_AbnormalAtBound()))
    assert ok.status is FitStatus.AT_BOUNDARY
    assert any("KKT" in w for w in ok.warnings)
    # 偏离最优点 10% 时 KKT 不成立，必须如实保留 NOT_CONVERGED
    off = ISS().fit(data, FitConfig(_AbnormalAtBound(scale_a=1.1)))
    assert off.status is FitStatus.NOT_CONVERGED


def test_iss_profile_recording_does_not_change_the_fit():
    data = _ntds26()
    plain = ISS()
    traced = ISS(record_path=True)
    expected = plain.fit(data, default_fit_config())
    actual = traced.fit(data, default_fit_config())
    assert (actual.params, actual.log_lik, actual.status) == (
        expected.params,
        expected.log_lik,
        expected.status,
    )
    assert not plain.profile_path
    assert len(traced.profile_path) == 20
    assert sum(attempt.selected for attempt in traced.profile_path) == 1
