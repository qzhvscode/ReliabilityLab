"""Tests for injected fit and MLE behavior."""

import numpy as np
import pytest

from reliabilitylab.data.contracts import from_intervals
from reliabilitylab.models.base import EstimationProblem, FitConfig, FitStatus, ReliabilityModel
from reliabilitylab.solvers.mle import MLESolver


class Dummy(ReliabilityModel):
    name = "test"
    family = "classical"

    def estimation_problem(self, data):
        values = data.intervals
        return EstimationProblem(
            ("rate",),
            lambda x: -len(values) * np.log(x[0]) + x[0] * sum(values),
            np.array([0.5]),
            ((1e-6, 10),),
        )

    def predict(self, steps):
        return []

    def predict_next(self, history):
        raise NotImplementedError

    def describe(self):
        raise NotImplementedError


def test_exponential_mle_and_hessian():
    data = from_intervals([1, 2, 3, 4], unit="hours")
    r = Dummy().fit(data, FitConfig(MLESolver()))
    assert r.status is FitStatus.OK
    assert r.params["rate"] == pytest.approx(0.4, abs=1e-8)
    assert r.std_err["rate"] == pytest.approx(0.2, rel=1e-4)
    assert r.aic == pytest.approx(2 - 2 * r.log_lik)


def test_fit_failure_is_returned():
    class FailedSolver:
        def solve(self, problem):
            raise ValueError("known failure")

    r = Dummy().fit(from_intervals([1], unit="hours"), FitConfig(FailedSolver()))
    assert r.status is FitStatus.FAILED
    assert "known failure" in r.warnings[0]


def test_solver_bad_inputs():
    with pytest.raises(ValueError):
        MLESolver(n_starts=0)
    p = EstimationProblem(("rate",), lambda x: x[0] ** 2, np.array([-1.0]), ((0, 3),))
    with pytest.raises(ValueError):
        MLESolver().solve(p)


def test_profile_solution_and_boundaries():
    problem = EstimationProblem(
        ("x",),
        lambda x: (x[0] - 2) ** 2,
        np.array([1.0]),
        ((0.01, 5),),
        profile=lambda: np.array([2.0]),
    )
    result = MLESolver().solve(problem)
    assert result.converged and result.x[0] == pytest.approx(2, abs=1e-7)
    boundary = EstimationProblem(("x",), lambda x: (x[0] - 2) ** 2, np.array([0.5]), ((0.01, 1),))
    assert MLESolver().solve(boundary).at_boundary


def test_metrics_dependency_injection():
    model = Dummy()
    with pytest.raises(RuntimeError):
        model.metrics([1], [1])
    model.fit(
        from_intervals([1, 2], unit="hours"),
        FitConfig(MLESolver(), metrics_backend=lambda a, p: (a, p)),
    )
    assert model.metrics([1], [2]) == ([1], [2])
