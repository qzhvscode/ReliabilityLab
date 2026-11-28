"""Tests for injected fit and MLE behavior."""

import numpy as np
import pytest

from reliabilitylab.data.contracts import from_intervals
from reliabilitylab.models.base import (
    EstimationIssue,
    EstimationProblem,
    FitConfig,
    FitStatus,
    ReliabilityModel,
)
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


def test_boundary_fit_status():
    class Boundary(Dummy):
        def estimation_problem(self, data):
            return EstimationProblem(
                ("x",), lambda x: (x[0] - 2) ** 2, np.array([0.5]), ((0.01, 1),)
            )

    model = Boundary()
    result = model.fit(from_intervals([1], unit="hours"), FitConfig(MLESolver()))
    assert result.status is FitStatus.AT_BOUNDARY
    assert model.fit_result is result


def test_unidentifiable_profile_propagates_status():
    class Unidentifiable(Dummy):
        def estimation_problem(self, data):
            def profile():
                raise EstimationIssue(FitStatus.NOT_IDENTIFIABLE, "no finite maximum")

            return EstimationProblem(
                ("x",), lambda x: x[0] ** 2, np.array([1.0]), ((0.01, 5),), profile=profile
            )

    model = Unidentifiable()
    r = model.fit(from_intervals([1], unit="hours"), FitConfig(MLESolver()))
    assert r.status is FitStatus.NOT_IDENTIFIABLE and r.params == {}
    assert "no finite maximum" in r.warnings[0]
    assert model.fit_result is r


def test_default_seed_consistency():
    from reliabilitylab.solvers import default_fit_config

    config = default_fit_config(seed=123)
    assert config.seed == 123 and config.solver.seed == 123


@pytest.mark.parametrize("source", ["ntds", "sys1"])
def test_go_standard_errors_against_closed_form(source):
    from scipy.optimize import brentq

    from reliabilitylab.data.registry import load_dataset

    if source == "ntds":
        intervals = [
            9,
            12,
            11,
            4,
            7,
            2,
            5,
            8,
            5,
            7,
            1,
            6,
            1,
            9,
            4,
            1,
            3,
            3,
            6,
            1,
            11,
            33,
            7,
            91,
            2,
            1,
        ]
        data = from_intervals(intervals, unit="days")
    else:
        data = load_dataset("sys1")
    times = data.times
    n, T = data.n, data.end_time

    def profile():
        def score(b):
            return n / b - times.sum() - n * T / np.expm1(b * T)

        b = brentq(score, 1e-12, 1 / T * 100)
        return np.array([n / (-np.expm1(-b * T)), b])

    def negative(x):
        a, b = x
        return -(n * np.log(a * b) - b * times.sum() - a * (-np.expm1(-b * T)))

    class GO(Dummy):
        def estimation_problem(self, data):
            return EstimationProblem(
                ("a", "b"), negative, profile(), ((1e-9, 1e8), (1e-12, 1)), profile=profile
            )

    result = GO().fit(data, FitConfig(MLESolver()))
    assert result.status is FitStatus.OK and result.std_err is not None
    a, b = result.params["a"], result.params["b"]
    e = np.exp(-b * T)
    hessian = np.array([[n / a**2, T * e], [T * e, n / b**2 - a * T**2 * e]])
    expected = np.sqrt(np.diag(np.linalg.inv(hessian)))
    actual = np.array([result.std_err["a"], result.std_err["b"]])
    np.testing.assert_allclose(actual, expected, rtol=1e-3)
    print(source, "numeric", actual, "analytic", expected)


@pytest.mark.parametrize(
    ("success", "message", "gradient", "expected"),
    [
        (False, "ABNORMAL: line search", 1e-8, True),
        (False, "ABNORMAL: line search", 0.1, False),
        (False, "STOP: iteration limit", 1e-8, False),
        (True, "CONVERGENCE", 0.1, False),
    ],
)
def test_abnormal_only_accepted_at_stationary_point(
    monkeypatch, success, message, gradient, expected
):
    from scipy.optimize import OptimizeResult

    import reliabilitylab.solvers.mle as module

    def pretend_minimize(*args, **kwargs):
        # For f(x)=(x-1)^2, x=1+gradient/2 has exactly this gradient.
        point = 1.0 + gradient / 2
        return OptimizeResult(
            x=np.array([point]),
            fun=(point - 1.0) ** 2,
            jac=np.array([gradient]),
            nit=1,
            success=success,
            message=message,
        )

    monkeypatch.setattr(module, "minimize", pretend_minimize)
    problem = EstimationProblem(
        ("x",), lambda x: (x[0] - 1) ** 2, np.array([1.0]), ((0.0, 2.0),), transform="none"
    )
    result = MLESolver(n_starts=1).solve(problem)
    assert result.converged is expected
    assert ("accepted as stationary" in result.message) is (expected and not success)
    if not expected:

        class ProblemModel(Dummy):
            def estimation_problem(self, data):
                return problem

        fit = ProblemModel().fit(from_intervals([1], unit="h"), FitConfig(MLESolver(n_starts=1)))
        assert fit.status is FitStatus.NOT_CONVERGED


@pytest.mark.parametrize(("n", "expected"), [(102, 109.61), (119, 131.09)])
def test_sys1_jm_profile_is_finite_and_converged(n, expected):
    from reliabilitylab.data.contracts import from_failure_times
    from reliabilitylab.data.registry import load_dataset
    from reliabilitylab.models.jm import JM
    from reliabilitylab.solvers import default_fit_config

    data = load_dataset("sys1")
    fit = JM().fit(from_failure_times(data.times[:n], unit=data.unit), default_fit_config())
    assert fit.status is FitStatus.OK
    assert fit.params["N0"] == pytest.approx(expected, abs=0.01)


def test_mle_trace_preserves_result_and_records_every_start():
    problem = EstimationProblem(
        ("rate",),
        lambda x: float((x[0] - 2.0) ** 2),
        np.array([0.5]),
        ((0.01, 5.0),),
    )
    baseline = MLESolver(n_starts=4, seed=23).solve(problem)
    traced = MLESolver(n_starts=4, seed=23, record_path=True).solve(problem)
    np.testing.assert_array_equal(traced.x, baseline.x)
    assert (traced.fun, traced.n_iter, traced.message) == (
        baseline.fun,
        baseline.n_iter,
        baseline.message,
    )
    assert baseline.path == ()
    assert len(traced.path) == 4
    assert traced.path[0].points[0].x == (0.5,)
    assert sum(attempt.selected for attempt in traced.path) == 1
    selected = next(attempt for attempt in traced.path if attempt.selected)
    assert selected.points[-1].x == tuple(traced.x)
    assert selected.points[-1].fun == traced.fun
    for attempt in traced.path:
        assert len(attempt.points) >= attempt.n_iter + 1
        assert all(p.fun == problem.neg_log_lik(np.array(p.x)) for p in attempt.points)


def test_profiled_trace_marks_unchanged_start_and_end():
    problem = EstimationProblem(
        ("rate",),
        lambda x: float((x[0] - 2.0) ** 2),
        np.array([0.5]),
        ((0.01, 5.0),),
        profile=lambda: np.array([2.0]),
    )
    traced = MLESolver(record_path=True).solve(problem)
    (attempt,) = traced.path
    assert attempt.selected and traced.n_iter == 0
    start, end = attempt.points
    assert start == end and end.x == (2.0,)
