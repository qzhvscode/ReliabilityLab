"""Ohba inflection S-shaped NHPP (textbook 5.1.4, eqs. 5.26–5.30, pp.89–90)."""

import math
from dataclasses import replace

import numpy as np
from scipy.optimize import minimize
from scipy.special import gammaln

from reliabilitylab.data.contracts import EventData, GroupedData
from reliabilitylab.models.base import (
    EstimationIssue,
    EstimationProblem,
    FitConfig,
    FitResult,
    FitStatus,
    ModelCard,
)
from reliabilitylab.models.nhpp import NHPP

BETA_MIN = 1e-10
"""Lower bound for the inflection factor; at this bound ISS reduces to GO."""


def _shape(t: np.ndarray | float, b: float, beta: float) -> np.ndarray | float:
    """Normalised mean F(t) = m(t)/a = (1 − e^(−bt)) / (1 + βe^(−bt))."""
    e = np.exp(-b * np.asarray(t, dtype=float))
    return -np.expm1(-b * np.asarray(t, dtype=float)) / (1 + beta * e)


class ISS(NHPP):
    """Inflection S-shaped model; detection rate b(t) = b / (1 + βe^(−bt)) (eq. 5.26)."""

    name = "ISS"

    def fit(self, data: EventData | GroupedData, config: FitConfig) -> FitResult:
        """Fit; when β sits on its lower bound, explain that ISS has reduced to GO."""
        result = super().fit(data, config)
        if result.status is FitStatus.AT_BOUNDARY and result.params.get("beta", 1.0) <= 1e-6:
            result = replace(
                result, warnings=(*result.warnings, "β→0，ISS 退化为 GO（参数即 GO 的 MLE）")
            )
            self.fit_result = result
        return result

    def estimation_problem(self, data: EventData | GroupedData) -> EstimationProblem:
        """Event likelihood Σ ln λ(tᵢ) − m(T) (eq. 5.29) or grouped Poisson (eq. 5.30).

        Given (b, β), the MLE of a is closed form: a = n / F(T), with T the observation
        end (event data, censoring included) or the last bin edge (grouped data).
        """
        if isinstance(data, EventData):
            n = data.n
            T = float(data.end_time)
            times = np.asarray(data.times, dtype=float)
        else:
            n = int(data.counts.sum())
            T = float(data.edges[-1])
            edges = np.asarray(data.edges, dtype=float)
            counts = np.asarray(data.counts, dtype=float)
        if n < 3 or T <= 0:
            raise ValueError("insufficient observations")

        def nll(v: np.ndarray) -> float:
            a, b, beta = v
            if a <= 0 or b <= 0 or beta < 0:
                return math.inf
            with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                if isinstance(data, EventData):
                    log_lam = (
                        math.log(a * b * (1 + beta))
                        - b * times
                        - 2 * np.log1p(beta * np.exp(-b * times))
                    )
                    value = -float(log_lam.sum()) + a * float(_shape(T, b, beta))
                else:
                    mass = a * np.diff(_shape(edges, b, beta))
                    if np.any(mass <= 0):
                        return math.inf
                    value = float(np.sum(mass - counts * np.log(mass) + gammaln(counts + 1)))
            return value if math.isfinite(value) else math.inf

        def profiled(z: np.ndarray) -> float:
            b, beta = np.exp(z)
            f_end = float(_shape(T, b, beta))
            if not f_end > 0:
                return math.inf
            return nll(np.array([n / f_end, b, beta]))

        z_bounds = [(math.log(1e-8 / T), math.log(1e3 / T)), (math.log(BETA_MIN), math.log(1e6))]

        def profile() -> np.ndarray:
            best = None
            for scale in (0.3, 1.0, 3.0, 10.0):
                for beta0 in (0.01, 0.1, 1.0, 10.0, 100.0):
                    z0 = np.array([math.log(scale / T), math.log(beta0)])
                    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                        r = minimize(profiled, z0, method="L-BFGS-B", bounds=z_bounds)
                    if np.isfinite(r.fun) and (best is None or r.fun < best.fun):
                        best = r
            if best is None:
                raise EstimationIssue(FitStatus.FAILED, "ISS profile search found no finite point")
            b, beta = np.exp(best.x)
            if best.x[0] <= z_bounds[0][0] + 1e-6:
                raise EstimationIssue(FitStatus.NOT_IDENTIFIABLE, "b→0、a→∞，似然无有限内点极大")
            if best.x[1] >= z_bounds[1][1] - 1e-6 or best.x[0] >= z_bounds[0][1] - 1e-6:
                raise EstimationIssue(
                    FitStatus.NOT_IDENTIFIABLE, "β→∞：失效仍在加速，拐点尚未出现，参数不可辨识"
                )
            beta = max(float(beta), BETA_MIN)
            a = n / float(_shape(T, b, beta))
            if a > 1e3 * n:
                raise EstimationIssue(
                    FitStatus.NOT_IDENTIFIABLE, "a→∞：观测期内远未饱和，总故障数不可辨识"
                )
            return np.array([a, b, beta])

        start = np.array([n * 1.5, 1.0 / T, 1.0])
        return EstimationProblem(
            ("a", "b", "beta"),
            nll,
            start,
            ((1e-10, math.inf), (1e-15, math.inf), (BETA_MIN, math.inf)),
            profile=profile,
        )

    def mean_value(self, t: float) -> float:
        """m(t) = a(1 − e^(−bt)) / (1 + βe^(−bt)) (p.90; the book prints e^(bt) in error)."""
        p = self._params()
        if t < 0:
            raise ValueError("time must be nonnegative")
        return p["a"] * float(_shape(t, p["b"], p["beta"]))

    def intensity(self, t: float) -> float:
        """λ(t) = ab(1 + β)e^(−bt) / (1 + βe^(−bt))² (p.90)."""
        p = self._params()
        if t < 0:
            raise ValueError("time must be nonnegative")
        e = math.exp(-p["b"] * t)
        return p["a"] * p["b"] * (1 + p["beta"]) * e / (1 + p["beta"] * e) ** 2

    def inverse_mean(self, count: float) -> float | None:
        """t = −ln[(1 − y)/(1 + βy)] / b with y = count/a; None when count ≥ a."""
        p = self._params()
        if count < 0:
            raise ValueError("count must be nonnegative")
        y = count / p["a"]
        if y >= 1:
            return None
        return -math.log((1 - y) / (1 + p["beta"] * y)) / p["b"]

    def describe(self) -> ModelCard:
        """Describe ISS and its inflection factor."""
        return ModelCard(
            self.name,
            "Inflection S-shaped (Ohba 1984)",
            "classical",
            ("NHPP", "检测率 b(t)=b/(1+βe^(−bt)) 随时间上升", "β=0 时退化为 GO"),
            {
                "均值": "a(1−e^(−bt))/(1+βe^(−bt))，p90",
                "强度": "ab(1+β)e^(−bt)/(1+βe^(−bt))²，p90",
                "似然": "式5.29（事件）、式5.30（分组）",
            },
            {"a": "期望总故障数", "b": "故障检测率", "beta": "拐点因子"},
        )
