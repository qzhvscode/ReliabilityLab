"""Goel–Okumoto exponential NHPP (textbook 5.11–5.19, pp.86–88)."""

import math

import numpy as np
from scipy.optimize import brentq
from scipy.special import gammaln

from reliabilitylab.data.contracts import EventData, GroupedData
from reliabilitylab.models.base import EstimationIssue, EstimationProblem, FitStatus, ModelCard
from reliabilitylab.models.nhpp import NHPP


class GO(NHPP):
    """Bounded exponential mean NHPP, event or grouped counts."""

    name = "GO"

    def estimation_problem(self, data: EventData | GroupedData) -> EstimationProblem:
        """Event and grouped likelihood; include full censoring interval (5.14–5.19)."""
        n = data.n if isinstance(data, EventData) else int(data.counts.sum())
        T = float(data.end_time if isinstance(data, EventData) else data.edges[-1])
        if n < 2 or T <= 0:
            raise ValueError("insufficient observations")

        def nll(v):
            a, b = v
            if a <= 0 or b <= 0:
                return math.inf
            if isinstance(data, EventData):
                return float(-n * math.log(a * b) + b * data.times.sum() + a * (-np.expm1(-b * T)))
            edges = data.edges
            counts = data.counts
            mass = a * np.exp(-b * edges[:-1]) * (-np.expm1(-b * np.diff(edges)))
            if np.any(mass <= 0):
                return math.inf
            return float(np.sum(mass - counts * np.log(mass) + gammaln(counts + 1)))

        def profile():
            if isinstance(data, EventData):
                if n * T / 2 <= float(data.times.sum()):
                    raise EstimationIssue(
                        FitStatus.NOT_IDENTIFIABLE, "GO has no finite interior MLE"
                    )

                def score(b):
                    return n / b - float(data.times.sum()) - n * T / np.expm1(b * T)

                b = brentq(score, 1e-8 / T, 40 / T, xtol=1e-14)
                return np.array([n / (-np.expm1(-b * T)), b])
            # Grouped likelihood profile: a=n/F and solve its score.
            edges = data.edges
            widths = np.diff(edges)

            def F(b):
                return np.exp(-b * edges[0]) * (-np.expm1(-b * (edges[-1] - edges[0])))

            def score(b):
                group_derivative = -edges[:-1] + widths / np.expm1(b * widths)
                total_derivative = -edges[0] + (edges[-1] - edges[0]) / np.expm1(
                    b * (edges[-1] - edges[0])
                )
                return float(np.dot(data.counts, group_derivative) - n * total_derivative)

            lo, hi = 1e-5 / T, 40 / T
            if score(lo) <= 0:
                raise EstimationIssue(
                    FitStatus.NOT_IDENTIFIABLE, "强度不递减，似然在 b→0 处取上确界"
                )
            if score(hi) >= 0:
                raise EstimationIssue(FitStatus.NOT_IDENTIFIABLE, "分组 GO 剖面得分未发现有限根")
            b = brentq(score, lo, hi, xtol=1e-14)
            return np.array([n / F(b), b])

        start = np.array([n * 1.5, 1 / T])
        return EstimationProblem(
            ("a", "b"), nll, start, ((1e-10, math.inf), (1e-15, math.inf)), profile=profile
        )

    def mean_value(self, t: float) -> float:
        """Mean m(t)=a(1-exp(-bt)), textbook (5.11)."""
        p = self._params()
        if t < 0:
            raise ValueError("time must be nonnegative")
        return p["a"] * (-math.expm1(-p["b"] * t))

    def intensity(self, t: float) -> float:
        """Intensity ab exp(-bt), textbook (5.12)."""
        p = self._params()
        if t < 0:
            raise ValueError("time must be nonnegative")
        return p["a"] * p["b"] * math.exp(-p["b"] * t)

    def inverse_mean(self, count: float) -> float | None:
        """Invert mean; the limiting expected count is not attained."""
        p = self._params()
        if count < 0:
            raise ValueError("count must be nonnegative")
        if count >= p["a"]:
            return None
        return -math.log1p(-count / p["a"]) / p["b"]

    def describe(self) -> ModelCard:
        """Describe GO and the bounded mean."""
        return ModelCard(
            self.name,
            "Goel–Okumoto",
            "classical",
            ("NHPP、失效强度递减",),
            {"均值": "a(1−e^(−bt))，式5.11", "强度": "ab e^(−bt)，式5.12"},
            {"a": "期望总失效数", "b": "检出率"},
        )
