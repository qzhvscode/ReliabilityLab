import numpy as np
import pytest

from reliabilitylab.data.contracts import from_grouped, from_intervals
from reliabilitylab.models.base import FitStatus, PredStatus
from reliabilitylab.models.datadriven import (
    NEGATIVE,
    DataDrivenModel,
    InsufficientHistory,
    TrainOutcome,
    make_windows,
)
from reliabilitylab.solvers import default_fit_config


class Drift(DataDrivenModel):
    """Toy model: next interval = last interval + step (step may be negative)."""

    name = "drift"

    def __init__(self, step: float = 1.0):
        self.step = step

    def _train(self, series, config):
        return TrainOutcome({"step": self.step})

    def _one_step(self, series):
        if len(series) < 1:
            raise InsufficientHistory("needs one interval")
        return float(series[-1] + self.step)

    def describe(self):
        raise NotImplementedError


def test_make_windows_matches_textbook_layout():
    X, y = make_windows([1, 2, 3, 4, 5, 6], 3)
    assert X.tolist() == [[1, 2, 3], [2, 3, 4], [3, 4, 5]]
    assert y.tolist() == [4, 5, 6]
    with pytest.raises(ValueError):
        make_windows([1, 2, 3], 3)
    with pytest.raises(ValueError):
        make_windows([1, 2, 3], 0)


def test_unfitted_and_grouped_inputs():
    model = Drift()
    data = from_intervals([1, 2, 3], unit="h")
    assert model.predict_next(data).status is PredStatus.NOT_FITTED
    assert model.predict(2)[0].status is PredStatus.NOT_FITTED
    with pytest.raises(TypeError):
        model.estimation_problem(data)
    grouped = from_grouped([0, 1, 2], [1, 2], unit="days")
    result = model.fit(grouped, default_fit_config())
    assert result.status is FitStatus.FAILED and not result.params


def test_point_basis_and_recursion():
    model = Drift(step=2.0)
    data = from_intervals([1, 2, 3], unit="h")
    assert model.fit(data, default_fit_config()).status is FitStatus.OK
    nxt = model.predict_next(data)
    assert (nxt.index, nxt.point, nxt.basis) == (4, 5.0, "regression_point")
    steps = model.predict(3)
    assert [f.point for f in steps] == [5.0, 7.0, 9.0]  # 每步把上一步预测作为输入
    assert {f.basis for f in steps} == {"recursive_point"}


def test_negative_prediction_is_flagged_not_clipped():
    model = Drift(step=-10.0)
    data = from_intervals([1, 2, 3], unit="h")
    model.fit(data, default_fit_config())
    f = model.predict_next(data)
    assert f.status is PredStatus.OK
    assert f.point == -7.0 and f.reason == NEGATIVE


def test_nonfinite_prediction_fails_explicitly():
    model = Drift(step=np.inf)
    data = from_intervals([1, 2, 3], unit="h")
    model.fit(data, default_fit_config())
    f = model.predict_next(data)
    assert f.status is PredStatus.FAILED and f.point is None


def test_prediction_exception_isolated_and_recursive_stops(monkeypatch):
    model = Drift()
    data = from_intervals([1, 2, 3], unit="h")
    model.fit(data, default_fit_config())
    calls = []

    def broken(series):
        calls.append(len(series))
        raise ValueError("invalid numerical input")

    monkeypatch.setattr(model, "_one_step", broken)
    single = model.predict_next(data)
    assert single.status is PredStatus.FAILED and "ValueError" in single.reason
    calls.clear()
    results = model.predict(3)
    assert calls == [3]
    assert [p.index for p in results] == [4, 5, 6]
    assert all(p.status is PredStatus.FAILED and p.point is None for p in results)
    assert "previous recursive prediction failed" in results[-1].reason


def test_bp_extreme_history_returns_failed():
    from reliabilitylab.data.contracts import from_failure_times
    from reliabilitylab.data.registry import load_dataset
    from reliabilitylab.models.bp import BP

    data = load_dataset("ntds")
    model = BP()
    result = model.fit(from_failure_times(data.times[:26], unit=data.unit), default_fit_config())
    assert result.status is FitStatus.OK
    history = from_failure_times([1, 2, 3, 4, 5, 1e308], unit="days")
    forecast = model.predict_next(history)
    assert forecast.status is PredStatus.FAILED and forecast.point is None and forecast.reason
