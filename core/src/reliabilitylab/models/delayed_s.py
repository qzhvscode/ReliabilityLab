"""Delayed S-shaped NHPP for the simulation lab."""

import math

import numpy as np
from scipy.optimize import brentq
from scipy.special import gammainc, gammaincinv

from reliabilitylab.data.contracts import EventData, GroupedData
from reliabilitylab.models.base import EstimationIssue, EstimationProblem, FitStatus, ModelCard
from reliabilitylab.models.nhpp import NHPP


class DelayedS(NHPP):
    """Counts follow m(t) = a [1 − (1 + bt) exp(−bt)]."""

    name = "DELAYED_S"

    def estimation_problem(self, data: EventData | GroupedData) -> EstimationProblem:
        """Profile the asymptotic count and solve for the detection rate."""
        if not isinstance(data, EventData) or data.n < 2 or np.any(data.times <= 0):
            raise ValueError("delayed S fits at least two strictly positive event times")
        n, horizon = data.n, data.end_time
        total = float(data.times.sum())
        log_times = float(np.log(data.times).sum())

        def nll(values):
            a, b = values
            return float(
                a * gammainc(2, b * horizon)
                - n * (np.log(a) + 2 * np.log(b))
                - log_times
                + b * total
            )

        def profile():
            def score(b):
                x = float(b * horizon)
                ratio = math.exp(2 * math.log(x) - x) / gammainc(2, x)
                return 2 * n - b * total - n * ratio

            low, high = 1e-5 / horizon, max(40 / horizon, 4 * n / total)
            if score(low) <= 0 or score(high) >= 0:
                raise EstimationIssue(
                    FitStatus.NOT_IDENTIFIABLE,
                    "delayed S has no finite interior likelihood maximum",
                )
            b = brentq(score, low, high, xtol=1e-14)
            return np.array([n / gammainc(2, b * horizon), b])

        return EstimationProblem(
            ("a", "b"),
            nll,
            np.array([n * 1.5, 1 / horizon]),
            ((1e-10, math.inf), (1e-15, math.inf)),
            profile=profile,
        )

    def mean_value(self, t: float) -> float:
        """Return expected cumulative failures."""
        if t < 0:
            raise ValueError("time must be nonnegative")
        p = self._params()
        return float(p["a"] * gammainc(2, p["b"] * t))

    def intensity(self, t: float) -> float:
        """Return the derivative of the mean."""
        if t < 0:
            raise ValueError("time must be nonnegative")
        p = self._params()
        x = p["b"] * t
        return p["a"] * p["b"] * x * math.exp(-x)

    def inverse_mean(self, count: float) -> float | None:
        """Invert the bounded mean for reachable counts."""
        if count < 0:
            raise ValueError("count must be nonnegative")
        p = self._params()
        return float(gammaincinv(2, count / p["a"]) / p["b"]) if count < p["a"] else None

    def describe(self) -> ModelCard:
        """Return the simulation-lab model definition."""
        return ModelCard(
            self.name,
            "Yamada delayed S-shaped NHPP",
            "classical",
            ("事件强度先升后降",),
            {"均值": "a[1−(1+bt)e^(−bt)]"},
            {"a": "期望总失效数", "b": "检出率"},
        )
