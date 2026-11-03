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


class PredStatus(StrEnum):
    """Explicit outcomes of an interval forecast."""

    OK = "ok"
    NO_FINITE_MEDIAN = "no_finite_median"
    EXHAUSTED = "exhausted"
    NOT_FITTED = "not_fitted"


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
class SolverResult:
    """Solver output in original parameter space."""

    x: np.ndarray
    fun: float
    converged: bool
    n_iter: int
    at_boundary: bool
    message: str
    method: str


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
    """Solver, seed, and optionally injected metrics implementation."""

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


@dataclass(frozen=True)
class IntervalForecast:
    """Forecast for one failure interval, with status for unavailable values."""

    index: int
    median: float | None
    mean: float | None
    status: PredStatus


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
    _metrics_backend: MetricsBackend | None = None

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
            return self._finalize(problem, solved, n_obs, time.perf_counter() - start)
        except Exception as exc:
            return FitResult(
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
        warnings = []
        if status is FitStatus.OK:
            try:
                x = np.asarray(result.x, dtype=float)
                step = np.finfo(float).eps ** 0.25 * np.maximum(1.0, np.abs(x))
                hessian = np.empty((len(x), len(x)))
                f = problem.neg_log_lik
                for i in range(len(x)):
                    ei = np.zeros(len(x))
                    ei[i] = step[i]
                    for j in range(len(x)):
                        ej = np.zeros(len(x))
                        ej[j] = step[j]
                        hessian[i, j] = (
                            f(x + ei + ej) - f(x + ei - ej) - f(x - ei + ej) + f(x - ei - ej)
                        ) / (4 * step[i] * step[j])
                if not np.all(np.isfinite(hessian)) or np.any(np.linalg.eigvalsh(hessian) <= 0):
                    raise ValueError("Hessian is not positive definite")
                errors = np.sqrt(np.diag(np.linalg.inv(hessian)))
                std_err = dict(zip(problem.param_names, map(float, errors), strict=True))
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

    @abstractmethod
    def describe(self) -> ModelCard:
        """Describe the model and assumptions."""
