"""Model contracts and solver/metrics dependency inversion."""

from __future__ import annotations

import math
import time
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal, Protocol

import numpy as np

from reliabilitylab.data.contracts import EventData, GroupedData


class FitStatus(StrEnum):
    """Explicit outcomes of model fitting."""

    OK = "ok"
    NOT_CONVERGED = "not_converged"
    AT_BOUNDARY = "at_boundary"
    NOT_IDENTIFIABLE = "not_identifiable"
    FAILED = "failed"


class EstimationIssue(Exception):
    """Model-declared estimation outcome that is not a valid fit."""

    def __init__(self, status: FitStatus, reason: str):
        if status not in (
            FitStatus.NOT_IDENTIFIABLE,
            FitStatus.AT_BOUNDARY,
            FitStatus.NOT_CONVERGED,
            FitStatus.FAILED,
        ):
            raise ValueError("EstimationIssue requires a non-OK status")
        super().__init__(reason)
        self.status = status
        self.reason = reason


class PredStatus(StrEnum):
    """Explicit outcomes of an interval forecast."""

    OK = "ok"
    NO_FINITE_MEDIAN = "no_finite_median"
    EXHAUSTED = "exhausted"
    NOT_FITTED = "not_fitted"
    FAILED = "failed"


@dataclass(frozen=True)
class EstimationProblem:
    """Likelihood in original parameter space and optional profile solution."""

    param_names: tuple[str, ...]
    neg_log_lik: Callable[[np.ndarray], float]
    x0: np.ndarray
    bounds: tuple[tuple[float, float], ...]
    transform: Literal["log", "none"] = "log"
    profile: Callable[[], np.ndarray] | None = None


@dataclass(frozen=True)
class SolverPathPoint:
    """One solver position in original parameter space and its objective."""

    x: tuple[float, ...]
    fun: float


@dataclass(frozen=True)
class SolverAttempt:
    """The actual starting point, accepted iterates, and optimizer exit."""

    points: tuple[SolverPathPoint, ...]
    selected: bool
    n_iter: int
    message: str


@dataclass(frozen=True)
class SolverResult:
    """Solver output in original parameter space."""

    x: np.ndarray
    fun: float
    converged: bool
    n_iter: int
    at_boundary: bool
    message: str
    method: str
    path: tuple[SolverAttempt, ...] = ()


class Solver(Protocol):
    """Injected estimation backend."""

    def solve(self, problem: EstimationProblem) -> SolverResult:
        """Estimate parameters from an estimation problem."""
        ...


class MetricsBackend(Protocol):
    """Injected validation backend, owned by the upper layer."""

    def __call__(self, actual: Sequence[float], predicted: Sequence[float | None]) -> Any:
        """Compute metrics for matching observed and predicted sequences."""
        ...


@dataclass(frozen=True)
class FitConfig:
    """Injected solver and metrics; solver seed controls RNG, seed records experiment."""

    solver: Solver
    seed: int = 0
    metrics_backend: MetricsBackend | None = None


@dataclass(frozen=True)
class FitResult:
    """Fitted parameters, diagnostics and explicit status."""

    model: str
    params: dict[str, float]
    std_err: dict[str, float] | None
    log_lik: float
    aic: float
    n_obs: int
    status: FitStatus
    warnings: tuple[str, ...]
    solver: str
    elapsed_s: float
    covariance: tuple[tuple[float, ...], ...] | None = None
    """Covariance of the estimates in original parameter space.

    Rows and columns follow the key order of ``params``. ``None`` when the fit
    is not OK or the Hessian is not positive definite; ``std_err`` holds the
    square roots of the diagonal.
    """


@dataclass(frozen=True)
class IntervalForecast:
    """Forecast for one failure interval, with status for unavailable values."""

    index: int
    median: float | None
    mean: float | None
    status: PredStatus
    basis: Literal[
        "conditional_median",
        "expected_path",
        "regression_point",
        "recursive_point",
        "ensemble",
    ] = "conditional_median"
    reason: str = ""
    point: float | None = None
    """Value used for scoring, filled by the model according to ``basis``."""


@dataclass(frozen=True)
class ModelCard:
    """Model identity, assumptions, formulas, and parameter descriptions."""

    name: str
    full_name: str
    family: str
    assumptions: tuple[str, ...]
    formulas: dict[str, str]
    params: dict[str, str]


class ReliabilityModel(ABC):
    """Abstract model using injected solver and metric backend."""

    name: str
    family: Literal["classical", "ai", "timeseries"]
    provides_predictive: bool = False
    """Whether ``predictive_logpdf`` / ``predictive_cdf`` are implemented."""
    _metrics_backend: MetricsBackend | None = None
    fit_result: FitResult | None = None

    @abstractmethod
    def estimation_problem(self, data: EventData | GroupedData) -> EstimationProblem:
        """Define the model-specific estimation problem."""

    def fit(self, data: EventData | GroupedData, config: FitConfig) -> FitResult:
        """Estimate via the injected solver; return FAILED on exceptions."""
        start = time.perf_counter()
        self._metrics_backend = config.metrics_backend
        n_obs = data.n if isinstance(data, EventData) else int(data.counts.sum())
        try:
            problem = self.estimation_problem(data)
            solved = config.solver.solve(problem)
            result = self._finalize(problem, solved, n_obs, time.perf_counter() - start)
            self.fit_result = result
            return result
        except EstimationIssue as exc:
            result = FitResult(
                self.name,
                {},
                None,
                math.nan,
                math.nan,
                n_obs,
                exc.status,
                (exc.reason,),
                type(config.solver).__name__,
                time.perf_counter() - start,
            )
            self.fit_result = result
            return result
        except Exception as exc:
            result = FitResult(
                self.name,
                {},
                None,
                math.nan,
                math.nan,
                n_obs,
                FitStatus.FAILED,
                (f"{type(exc).__name__}: {exc}",),
                type(config.solver).__name__,
                time.perf_counter() - start,
            )
            self.fit_result = result
            return result

    def _finalize(
        self, problem: EstimationProblem, result: SolverResult, n_obs: int, elapsed: float
    ) -> FitResult:
        """Convert solver outcome to a fit result; uncertainty is unavailable by default."""
        status = FitStatus.OK if result.converged else FitStatus.NOT_CONVERGED
        if result.converged and result.at_boundary:
            status = FitStatus.AT_BOUNDARY
        if (
            len(result.x) != len(problem.param_names)
            or not np.all(np.isfinite(result.x))
            or not math.isfinite(result.fun)
        ):
            raise ValueError("solver returned invalid parameters or objective")
        params = dict(zip(problem.param_names, map(float, result.x), strict=True))
        std_err = None
        covariance = None
        warnings = []
        if status is FitStatus.OK:
            try:
                x = np.asarray(result.x, dtype=float)
                if problem.transform == "log":
                    if np.any(x <= 0):
                        raise ValueError("log-space Hessian requires positive parameters")
                    center = np.log(x)
                    domain = [
                        (
                            np.log(lo) if lo > 0 else -np.inf,
                            np.log(hi) if np.isfinite(hi) else np.inf,
                        )
                        for lo, hi in problem.bounds
                    ]

                    def f(z):
                        return problem.neg_log_lik(np.exp(z))
                else:
                    center = x.copy()
                    domain = problem.bounds
                    f = problem.neg_log_lik
                step = np.finfo(float).eps ** 0.25 * np.maximum(1.0, np.abs(center))
                for i, (lo, hi) in enumerate(domain):
                    step[i] = min(step[i], (center[i] - lo) / 4, (hi - center[i]) / 4)
                if np.any(step <= 0) or not np.all(np.isfinite(step)):
                    raise ValueError("no valid Hessian step inside bounds")
                hessian = np.empty((len(x), len(x)))
                for i in range(len(x)):
                    ei = np.zeros(len(x))
                    ei[i] = step[i]
                    for j in range(len(x)):
                        ej = np.zeros(len(x))
                        ej[j] = step[j]
                        hessian[i, j] = (
                            f(center + ei + ej)
                            - f(center + ei - ej)
                            - f(center - ei + ej)
                            + f(center - ei - ej)
                        ) / (4 * step[i] * step[j])
                if not np.all(np.isfinite(hessian)) or np.any(np.linalg.eigvalsh(hessian) <= 0):
                    raise ValueError("Hessian is not positive definite")
                inverse = np.linalg.inv(hessian)
                # The reported standard errors keep the original expression so that
                # existing numbers do not change by a last-bit rounding difference.
                errors = np.sqrt(np.diag(inverse))
                if problem.transform == "log":
                    # Cov_θ = diag(θ) Cov_z diag(θ), with z = log θ.
                    covariance = inverse * np.outer(x, x)
                    errors = x * errors
                else:
                    covariance = inverse
                std_err = dict(zip(problem.param_names, map(float, errors), strict=True))
                covariance = tuple(tuple(float(value) for value in row) for row in covariance)
            except Exception as exc:
                warnings.append(f"Standard errors unavailable: {exc}")
        else:
            warnings.append("Standard errors unavailable for non-OK fit")
        if not result.converged:
            warnings.append(result.message)
        return FitResult(
            self.name,
            params,
            std_err,
            -result.fun,
            2 * len(params) + 2 * result.fun,
            n_obs,
            status,
            tuple(warnings),
            result.method,
            elapsed,
            covariance,
        )

    def metrics(self, actual: Sequence[float], predicted: Sequence[float | None]) -> Any:
        """Invoke the injected metrics backend; raise if none was configured."""
        if self._metrics_backend is None:
            raise RuntimeError("metrics backend not configured")
        return self._metrics_backend(actual, predicted)

    @abstractmethod
    def predict(self, steps: int) -> list[IntervalForecast]:
        """Forecast future intervals with frozen parameters."""

    @abstractmethod
    def predict_next(self, history: EventData) -> IntervalForecast:
        """Forecast the next interval conditional on history."""

    def predictive_logpdf(self, history: EventData, x: float) -> float:
        """Log density of the next interval at ``x``; models without one raise."""
        raise NotImplementedError(f"{type(self).__name__} has no predictive distribution")

    def predictive_cdf(self, history: EventData, x: float) -> float:
        """CDF of the next interval at ``x``; models without one raise."""
        raise NotImplementedError(f"{type(self).__name__} has no predictive distribution")

    @abstractmethod
    def describe(self) -> ModelCard:
        """Describe the model and assumptions."""
