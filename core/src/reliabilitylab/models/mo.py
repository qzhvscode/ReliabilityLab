"""Musa–Okumoto log-Poisson NHPP (textbook 5.20–5.25, pp.88–89)."""

import math

import numpy as np
from scipy.optimize import brentq

from reliabilitylab.data.contracts import EventData, GroupedData
from reliabilitylab.models.base import EstimationIssue, EstimationProblem, FitStatus, ModelCard
from reliabilitylab.models.nhpp import NHPP


class MO(NHPP):
    """Unbounded logarithmic NHPP with finite event-time input."""

    name = "MO"

    def estimation_problem(self, data: EventData | GroupedData) -> EstimationProblem:
        """Event log likelihood and beta profile (5.20–5.25); includes censor tail."""
        if not isinstance(data, EventData):
            raise ValueError("MO requires event data")
        n = data.n
        T = float(data.end_time)
        times = data.times
        if n < 2 or T <= 0:
            raise ValueError("insufficient observations")

        def nll(v):
            lam, theta = v
            if lam <= 0 or theta <= 0:
                return math.inf
            with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                beta = np.float64(lam) * np.float64(theta)
                value = -n * np.log(lam) + np.log1p(beta * times).sum() + np.log1p(beta * T) / theta
            return float(value) if np.isfinite(value) else math.inf

        def profile():
            if n * T / 2 <= float(times.sum()):
                raise EstimationIssue(
                    FitStatus.NOT_IDENTIFIABLE, "MO has no finite interior maximum"
                )

            def score(z):
                q = math.exp(z)
                return (
                    n / q
                    - np.sum((times / T) / (1 + q * times / T))
                    - n / ((1 + q) * math.log1p(q))
                )

            lo, hi = math.log(1e-6), math.log(1e8)
            if score(lo) <= 0 or score(hi) >= 0:
                raise EstimationIssue(FitStatus.NOT_IDENTIFIABLE, "MO profile has no finite root")
            beta = math.exp(brentq(score, lo, hi, xtol=1e-12)) / T
            theta = math.log1p(beta * T) / n
            return np.array([beta / theta, theta])

        start = np.array([n / T, 1 / n])
        return EstimationProblem(
            ("lambda0", "theta"),
            nll,
            start,
            ((1e-15, math.inf), (1e-15, math.inf)),
            profile=profile,
        )

    def mean_value(self, t: float) -> float:
        """m(t)=log(1+lambda0*theta*t)/theta, textbook (5.22)."""
        p = self._params()
        if t < 0:
            raise ValueError("time must be nonnegative")
        return math.log1p(p["lambda0"] * p["theta"] * t) / p["theta"]

    def intensity(self, t: float) -> float:
        """lambda(t)=lambda0/(1+lambda0*theta*t), textbook (5.23)."""
        p = self._params()
        if t < 0:
            raise ValueError("time must be nonnegative")
        return p["lambda0"] / (1 + p["lambda0"] * p["theta"] * t)

    def inverse_mean(self, count: float) -> float | None:
        """Invert m(t) when representable."""
        p = self._params()
        if count < 0:
            raise ValueError("count must be nonnegative")
        value = math.expm1(p["theta"] * count) / (p["lambda0"] * p["theta"])
        if not math.isfinite(value):
            raise OverflowError("MO inverse mean exceeds numerical range")
        return value

    def _conditional_mean(self, t: float) -> float | None:
        p = self._params()
        theta = p["theta"]
        beta = p["lambda0"] * theta
        return (1 + beta * t) / (beta * (1 / theta - 1)) if theta < 1 else None

    def describe(self) -> ModelCard:
        """Describe MO and its logarithmic mean."""
        return ModelCard(
            self.name,
            "Musa–Okumoto",
            "classical",
            ("NHPP、对数增长",),
            {"均值": "ln(1+λ₀θt)/θ，式5.22", "强度": "λ₀/(1+λ₀θt)，式5.23"},
            {"lambda0": "初始强度", "theta": "衰减参数"},
        )
