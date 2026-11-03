"""Initial NTDS regression checks; source: course textbook pp.84–89."""

import pytest

from reliabilitylab.data.contracts import from_intervals
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.models.base import FitStatus, PredStatus
from reliabilitylab.models.go import GO
from reliabilitylab.models.jm import JM
from reliabilitylab.models.mo import MO
from reliabilitylab.solvers import default_fit_config


@pytest.mark.parametrize(
    "cls,expected,ll,median",
    [
        (JM, {"N0": 31.215872, "phi": 0.00684937}, -81.895792, 19.402056),
        (GO, {"a": 33.993503, "b": 0.00579016}, -82.690150, 15.665539),
        (MO, {"lambda0": 0.19074574, "theta": 0.04273984}, -83.087378, 11.205288),
    ],
)
def test_first_26(cls, expected, ll, median):
    data = from_intervals(load_dataset("ntds").intervals[:26], unit="days")
    model = cls()
    result = model.fit(data, default_fit_config())
    assert result.status is FitStatus.OK
    for k, v in expected.items():
        assert result.params[k] == pytest.approx(v, rel=1e-5)
    assert result.log_lik == pytest.approx(ll, rel=1e-5)
    forecast = model.predict_next(data)
    assert forecast.status is PredStatus.OK
    assert forecast.median == pytest.approx(median, rel=1e-5)


def test_unfitted_models_report_status():
    data = from_intervals([1, 2, 3], unit="days")
    for cls in (JM, GO, MO):
        model = cls()
        assert model.predict(1)[0].status is PredStatus.NOT_FITTED
        assert model.predict_next(data).status is PredStatus.NOT_FITTED


def test_profile_vs_independent_multistart():
    from dataclasses import replace

    import numpy as np

    from reliabilitylab.solvers import MLESolver

    data = from_intervals(load_dataset("ntds").intervals[:26], unit="days")
    starts = {JM: [40.0, 0.005], GO: [45.0, 0.004], MO: [0.15, 0.03]}
    for cls, x0 in starts.items():
        model = cls()
        result = model.fit(data, default_fit_config())
        problem = replace(model.estimation_problem(data), profile=None, x0=np.asarray(x0))
        numerical = MLESolver(n_starts=10, seed=123).solve(problem)
        assert numerical.converged
        reference = np.array([result.params[k] for k in problem.param_names])
        np.testing.assert_allclose(numerical.x, reference, rtol=1e-5)


def test_31_fit_forecasts_future_not_retrospective():
    data = from_intervals(load_dataset("ntds").intervals[:31], unit="days")
    model = JM()
    fit = model.fit(data, default_fit_config())
    assert fit.status is FitStatus.OK
    predicted = model.predict(5)
    assert [x.index for x in predicted] == [32, 33, 34, 35, 36]
    assert predicted[0].mean == pytest.approx(363.13662031579076, rel=1e-5)
    assert predicted[1].status is PredStatus.EXHAUSTED


def test_sys1g_go_has_no_finite_interior_maximum():
    data = load_dataset("sys1g")
    assert sum(data.counts[:48]) == 42 and sum(data.counts[48:]) == 94
    result = GO().fit(data, default_fit_config())
    assert result.status is FitStatus.NOT_IDENTIFIABLE
    assert not result.params
