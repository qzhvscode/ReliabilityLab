"""Behavioral tests for classical models and censored input."""

import numpy as np
import pytest

from reliabilitylab.data.contracts import from_intervals
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.models.base import FitStatus, PredStatus
from reliabilitylab.models.go import GO
from reliabilitylab.models.jm import JM
from reliabilitylab.models.mo import MO
from reliabilitylab.solvers import default_fit_config


def _fit(cls):
    data = from_intervals(load_dataset("ntds").intervals[:26], unit="days")
    m = cls()
    r = m.fit(data, default_fit_config())
    assert r.status is FitStatus.OK
    return m, data


@pytest.mark.parametrize("cls", [GO, MO])
def test_nhpp_operations(cls):
    model, data = _fit(cls)
    assert model.mean_value(0) == 0
    assert model.intensity(0) > 0
    assert 0 < model.reliability(1, 1) < 1
    assert model.describe().name == cls.name
    assert model.predict(2)[0].status is PredStatus.OK
    assert model.predict_next(data).status is PredStatus.OK
    for fn in (model.mean_value, model.intensity, model.inverse_mean):
        with pytest.raises(ValueError):
            fn(-1)
    with pytest.raises(ValueError):
        model.reliability(-1, 1)
    with pytest.raises(ValueError):
        model.predict(-1)


def test_jm_operations_and_exhaustion():
    model, data = _fit(JM)
    assert model.intensity(data.n) > 0
    assert 0 < model.reliability(1, data.n) < 1
    assert model.describe().name == "JM"
    assert model.predict_next(data).status is PredStatus.OK
    with pytest.raises(ValueError):
        model.predict(-1)
    with pytest.raises(ValueError):
        model.reliability(-1, 0)
    with pytest.raises(ValueError):
        model.intensity(9999)
    far = from_intervals([1] * 40, unit="days")
    assert model.predict_next(far).status is PredStatus.EXHAUSTED
    assert any(x.status is PredStatus.EXHAUSTED for x in model.predict(10))


def test_go_no_finite_median():
    model, data = _fit(GO)
    assert model.inverse_mean(model.fit_result.params["a"]) is None
    far = from_intervals([1e8], unit="days")
    assert model.predict_next(far).status is PredStatus.NO_FINITE_MEDIAN
    assert any(x.status is PredStatus.NO_FINITE_MEDIAN for x in model.predict(20))


@pytest.mark.parametrize("cls", [JM, GO, MO])
def test_censoring_changes_fit(cls):
    original = load_dataset("sys1")
    without = from_intervals(original.intervals, unit=original.unit)
    full = cls().fit(original, default_fit_config())
    reduced = cls().fit(without, default_fit_config())
    assert full.status is FitStatus.OK and reduced.status is FitStatus.OK
    assert not np.isclose(full.log_lik, reduced.log_lik, atol=1e-6, rtol=0)


def test_jm_unidentifiable_decreasing():
    r = JM().fit(from_intervals(list(range(10, 0, -1)), unit="days"), default_fit_config())
    assert r.status is FitStatus.NOT_IDENTIFIABLE and r.params == {}


def test_go_grouped_matches_event_simulation():
    from reliabilitylab.data.contracts import from_failure_times

    rng = np.random.default_rng(11)
    arrivals = np.cumsum(rng.exponential(size=260))
    times = -np.log1p(-arrivals / 350) / 0.02
    event = from_failure_times(times, end_time=times[-1], unit="hours")
    grouped = event.to_grouped(np.linspace(0, event.end_time, 31))
    a = GO().fit(event, default_fit_config())
    b = GO().fit(grouped, default_fit_config())
    assert a.status is FitStatus.OK and b.status is FitStatus.OK
    for key in ("a", "b"):
        assert b.params[key] == pytest.approx(a.params[key], rel=0.15)


def test_jm_increasing_sequence_has_finite_solution():
    result = JM().fit(from_intervals(list(range(1, 11)), unit="days"), default_fit_config())
    assert result.status is FitStatus.OK
    assert result.params["N0"] == pytest.approx(11.1392368, rel=1e-5)
