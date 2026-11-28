"""GM(1,1) on failure times, textbook equations 6.17–6.27, pp.104–106."""

import math
from dataclasses import dataclass

import numpy as np

from reliabilitylab.data.contracts import EventData
from reliabilitylab.models.base import FitConfig, ModelCard
from reliabilitylab.models.datadriven import DataDrivenModel, InsufficientHistory, TrainOutcome


@dataclass(frozen=True)
class GMWindow:
    """Unregularized fit and diagnostics for one window of observed failure times."""

    a: float
    b: float
    alpha: float
    grade: int
    c: float | None
    p: float | None
    next_time: float


@dataclass(frozen=True)
class GM11Steps:
    """AGO, regression and time response for the fitted observation window."""

    original: tuple[float, ...]
    accumulated: tuple[float, ...]
    adjacent_means: tuple[float, ...]
    matrix_b: tuple[tuple[float, float], ...]
    vector_y: tuple[float, ...]
    fit: GMWindow
    response: tuple[float, ...]
    restored: tuple[float, ...]
    next_interval: float
    response_formula: str = "X(k+1)=(x(1)-b/a)·exp(-a·k)+b/a"


def grade(alpha: float) -> int:
    """Return textbook accuracy grade 1–4, or 0 when ineligible."""
    return next((i for i, limit in enumerate((0.01, 0.05, 0.10, 0.20), 1) if alpha <= limit), 0)


def fit_window(values: np.ndarray) -> GMWindow:
    """Estimate GM without regularization and calculate textbook diagnostics.

    Raises ValueError for degenerate series or unrepresentable predictions.
    """
    fit, _ = _solve_window(values, record_steps=False)
    return fit


def _solve_window(values: np.ndarray, *, record_steps: bool) -> tuple[GMWindow, GM11Steps | None]:
    x = np.asarray(values, dtype=float)
    if x.ndim != 1 or len(x) < 4 or not np.all(np.isfinite(x)):
        raise ValueError("GM window needs at least four finite times")
    if np.any(x == 0):
        raise ValueError("GM relative error undefined for zero observed time")
    ago = np.cumsum(x)
    z = (ago[1:] + ago[:-1]) / 2
    B = np.column_stack((-z, np.ones(len(z))))
    coeff, _, rank, _ = np.linalg.lstsq(B, x[1:], rcond=None)
    if rank < 2:
        raise ValueError("GM design matrix is singular")
    a, b = map(float, coeff)
    if abs(a) < 1e-12:
        raise ValueError("GM development coefficient is zero")
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        k = np.arange(len(x) + 1, dtype=float)
        response = (x[0] - b / a) * np.exp(-a * k) + b / a
        fitted = np.r_[x[0], np.diff(response)[: len(x) - 1]]
        residual = x - fitted
        alpha = float(np.mean(np.abs(residual / x)))
        s1 = float(np.std(x))
        c = float(np.std(residual) / s1) if s1 > 0 else None
        p = float(np.mean(np.abs(residual - np.mean(residual)) < 0.6745 * s1)) if s1 > 0 else None
        next_time = float(response[-1] - response[-2])
    if not all(math.isfinite(v) for v in (a, b, alpha, next_time)):
        raise ValueError("non-finite GM result")
    fit = GMWindow(a, b, alpha, grade(alpha), c, p, next_time)
    if not record_steps:
        return fit, None
    return fit, GM11Steps(
        tuple(map(float, x)),
        tuple(map(float, ago)),
        tuple(map(float, z)),
        tuple((-float(value), 1.0) for value in z),
        tuple(map(float, x[1:])),
        fit,
        tuple(map(float, response)),
        (*map(float, fitted), next_time),
        next_time - float(x[-1]),
    )


def gm11_steps(data: EventData, *, m: int = 7) -> GM11Steps:
    """Show the GM(1,1) solution on the final m observed event times.

    Call with a training prefix to reproduce historical windows. The next
    interval subtracts the last observed time, as in formal rolling scoring.
    """
    model = GM11(m)
    if not isinstance(data, EventData):
        raise ValueError("GM11 requires event data")
    if data.n < model.m:
        raise InsufficientHistory(f"GM11 requires {model.m} failure times")
    _, steps = _solve_window(np.cumsum(data.intervals)[-model.m :], record_steps=True)
    assert steps is not None
    return steps


class GM11(DataDrivenModel):
    """Equal-dimension rolling GM on the latest m observed failure times."""

    name = "GM11"
    family = "timeseries"

    def __init__(self, m: int = 7) -> None:
        if not isinstance(m, int) or isinstance(m, bool) or m < 4:
            raise ValueError("m must be an integer of at least 4")
        self.m = m

    def _window(self, series: np.ndarray) -> GMWindow:
        if len(series) < self.m:
            raise InsufficientHistory(f"GM11 requires {self.m} failure times")
        return fit_window(np.cumsum(series)[-self.m :])

    def _train(self, series: np.ndarray, config: FitConfig) -> TrainOutcome:
        w = self._window(series)
        params = {"a": w.a, "b": w.b, "alpha": w.alpha, "grade": float(w.grade)}
        if w.c is not None:
            params["C"] = w.c
        if w.p is not None:
            params["P"] = w.p
        return TrainOutcome(params)

    def _one_step(self, series: np.ndarray) -> float:
        try:
            window = self._window(series)
        except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:
            raise InsufficientHistory(str(exc)) from exc
        return window.next_time - float(np.sum(series))

    def predict(self, steps: int):
        """Recursively append predicted intervals; report numerical failure explicitly."""
        if steps < 0 or not self._ready():
            return super().predict(steps)
        from reliabilitylab.models.base import IntervalForecast, PredStatus

        series = list(self._train_series)
        out = []
        for k in range(1, steps + 1):
            index = len(self._train_series) + k
            try:
                value = self._one_step(np.asarray(series))
            except InsufficientHistory as exc:
                out.extend(
                    IntervalForecast(i, None, None, PredStatus.FAILED, "recursive_point", str(exc))
                    for i in range(index, len(self._train_series) + steps + 1)
                )
                break
            result = self._forecast(index, value, "recursive_point")
            out.append(result)
            if result.status is not PredStatus.OK:
                out.extend(
                    IntervalForecast(
                        i,
                        None,
                        None,
                        PredStatus.FAILED,
                        "recursive_point",
                        "preceding forecast failed",
                    )
                    for i in range(index + 1, len(self._train_series) + steps + 1)
                )
                break
            series.append(value)
        return out

    def describe(self) -> ModelCard:
        """Return textbook equations and fitting assumptions."""
        return ModelCard(
            self.name,
            "Grey Model GM(1,1)",
            "timeseries",
            ("失效时刻的等维新息",),
            {
                "累加": "式6.18",
                "最小二乘": "式6.20–6.21",
                "响应与还原": "式6.22–6.24",
                "精度": "式6.27",
            },
            {"a": "发展系数（其负值）", "b": "灰作用量"},
        )
