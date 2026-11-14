"""Jelinski–Moranda finite-fault model (textbook 5.1–5.8, pp.84–85)."""

import math
from dataclasses import replace

import numpy as np
from scipy.optimize import brentq

from reliabilitylab.data.contracts import EventData, GroupedData
from reliabilitylab.models.base import (
    EstimationIssue,
    EstimationProblem,
    FitConfig,
    FitStatus,
    IntervalForecast,
    ModelCard,
    PredStatus,
    ReliabilityModel,
)


class JM(ReliabilityModel):
    """Independent faults, perfect removal, piecewise exponential waiting times."""

    name = "JM"
    family = "classical"
    provides_predictive = True

    def fit(self, data: EventData | GroupedData, config: FitConfig):
        """Fit model and retain observed event count only on success."""
        result = super().fit(data, config)
        self._n = data.n if isinstance(data, EventData) and result.status is FitStatus.OK else 0
        return result

    def estimation_problem(self, data: EventData | GroupedData) -> EstimationProblem:
        """Form log likelihood and profile equation (5.6–5.8, p85).

        For uncensored observations the profile score at infinity has sign
        sum((i-1)*x_i)/sum(x_i) - (n-1)/2. Thus the no-finite-MLE criterion is
        sum((i-1)*x_i)/sum(x_i) <= (n-1)/2. Censored tails are included in both sums.
        """
        if not isinstance(data, EventData):
            raise ValueError("JM requires event data")
        x = data.intervals
        n = data.n
        tail = data.end_time - data.times[-1]
        if n < 2 or data.end_time <= 0:
            raise ValueError("insufficient events")
        idx = np.arange(n, dtype=float)
        total = float(np.sum(x) + tail)
        weighted = float(np.dot(idx, x) + n * tail)
        lower = float(n if tail > 0 else n - 1)

        def profile():
            if weighted / total <= (n - 1) / 2:
                raise EstimationIssue(
                    FitStatus.NOT_IDENTIFIABLE, "JM likelihood has no finite interior maximum"
                )

            def score(N):
                return float(np.sum(1 / (N - idx)) - n * total / (N * total - weighted))

            lo = np.nextafter(lower, np.inf)
            hi = max(n * 2.0, lo + 1)
            if score(lo) <= 0:
                raise EstimationIssue(
                    FitStatus.AT_BOUNDARY, "JM maximum at lower parameter boundary"
                )
            while score(hi) > 0 and hi < n * 1e7:
                hi *= 2
            if score(hi) > 0:
                raise EstimationIssue(FitStatus.NOT_IDENTIFIABLE, "JM profile has no finite root")
            N = brentq(score, lo, hi, xtol=1e-11)
            phi = n / (N * total - weighted)
            return np.array([N, phi])

        def nll(v):
            N, phi = v
            if N <= lower or phi <= 0:
                return math.inf
            return float(-n * math.log(phi) - np.log(N - idx).sum() + phi * (N * total - weighted))

        initial_n = lower + max(1.0, n * 0.25)
        start = np.array([initial_n, n / (initial_n * total - weighted)])
        return EstimationProblem(
            ("N0", "phi"),
            nll,
            start,
            ((np.nextafter(lower, np.inf), math.inf), (1e-15, math.inf)),
            profile=profile,
        )

    def predict_next(self, history: EventData) -> IntervalForecast:
        """Conditional exponential interval (5.1–5.4, p84)."""
        i = history.n
        r = self.fit_result
        if r is None or r.status is not FitStatus.OK:
            return IntervalForecast(i + 1, None, None, PredStatus.NOT_FITTED)
        rate = r.params["phi"] * (r.params["N0"] - i)
        if rate <= 0:
            return IntervalForecast(i + 1, None, None, PredStatus.EXHAUSTED)
        median = math.log(2) / rate
        return IntervalForecast(i + 1, median, 1 / rate, PredStatus.OK, point=median)

    def predict(self, steps: int) -> list[IntervalForecast]:
        """Frozen-parameter future intervals, no future observations used."""
        if steps < 0:
            raise ValueError("steps must be nonnegative")
        out = []
        r = self.fit_result
        n = getattr(self, "_n", 0)
        for k in range(1, steps + 1):
            if r is None or r.status is not FitStatus.OK:
                out.append(IntervalForecast(n + k, None, None, PredStatus.NOT_FITTED))
                continue
            rate = r.params["phi"] * (r.params["N0"] - n - k + 1)
            if rate <= 0:
                out.append(IntervalForecast(n + k, None, None, PredStatus.EXHAUSTED))
            else:
                out.append(IntervalForecast(n + k, math.log(2) / rate, 1 / rate, PredStatus.OK))
        # JM 的期望路径即逐步的指数均值 1/[φ(N₀−i)]。
        return [replace(item, basis="expected_path", point=item.mean) for item in out]

    def predictive_logpdf(self, history: EventData, x: float) -> float:
        """Exponential next-interval log density with rate φ(N₀−i); no density when exhausted."""
        if x < 0:
            return -math.inf
        rate = self.intensity(history.n)
        return math.log(rate) - rate * x

    def predictive_cdf(self, history: EventData, x: float) -> float:
        """Exponential next-interval CDF; EXHAUSTED has no distribution and raises."""
        if x <= 0:
            return 0.0
        rate = self.intensity(history.n)
        return -math.expm1(-rate * x)

    def intensity(self, failures: int) -> float:
        """Piecewise constant intensity after the specified number of failures."""
        r = self.fit_result
        if r is None or r.status is not FitStatus.OK:
            raise ValueError("model is not fitted")
        rate = r.params["phi"] * (r.params["N0"] - failures)
        if rate <= 0:
            raise ValueError("faults exhausted")
        return rate

    def reliability(self, delta: float, failures: int) -> float:
        """Conditional survival over delta given failure count (5.4, p84)."""
        if delta < 0:
            raise ValueError("delta must be nonnegative")
        return math.exp(-self.intensity(failures) * delta)

    def describe(self) -> ModelCard:
        """Return model assumptions and textbook equations."""
        return ModelCard(
            self.name,
            "Jelinski–Moranda",
            "classical",
            ("独立故障、完全修复",),
            {"强度": "φ(N₀−i)，式5.1", "似然": "式5.6–5.8"},
            {"N0": "初始故障数", "phi": "单位故障失效率"},
        )
