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
    SolverAttempt,
    SolverPathPoint,
)
from reliabilitylab.models.nhpp import NHPP

BETA_MIN = 1e-10
"""Lower bound for the inflection factor; at this bound ISS reduces to GO."""


def _shape(t: np.ndarray | float, b: float, beta: float) -> np.ndarray | float:
    """Normalised mean F(t) = m(t)/a = (1 − e^(−bt)) / (1 + βe^(−bt))."""
    e = np.exp(-b * np.asarray(t, dtype=float))
    return -np.expm1(-b * np.asarray(t, dtype=float)) / (1 + beta * e)


def _bound_kkt(nll, x: np.ndarray, grad_tol: float = 1e-3) -> bool:
    """KKT check at β's lower bound.

    The partial derivatives of −lnL with respect to ln a and ln b must vanish
    (|∂| ≤ ``grad_tol``, central differences), and the one-sided derivative with respect to
    β must be nonnegative (raising β cannot improve the likelihood).
    """
    f0 = nll(x)
    if not math.isfinite(f0):
        return False
    h = 1e-5
    for i in (0, 1):
        up, down = x.copy(), x.copy()
        up[i] *= math.exp(h)
        down[i] *= math.exp(-h)
        if abs((nll(up) - nll(down)) / (2 * h)) > grad_tol:
            return False
    step = x.copy()
    step[2] += 1e-6
    return (nll(step) - f0) / 1e-6 >= -grad_tol


class ISS(NHPP):
    """Inflection S-shaped model; detection rate b(t) = b / (1 + βe^(−bt)) (eq. 5.26)."""

    name = "ISS"

    def __init__(self, *, record_path: bool = False) -> None:
        self.record_path = record_path
        self.profile_path: tuple[SolverAttempt, ...] = ()

    def fit(self, data: EventData | GroupedData, config: FitConfig) -> FitResult:
        """Fit; when β sits on its lower bound, explain that ISS has reduced to GO.

        At the β bound L-BFGS-B's line search may terminate abnormally on some platforms
        even though the point is optimal. In that case the bound KKT conditions are checked
        directly (∂ lnL/∂a ≈ 0, ∂ lnL/∂b ≈ 0, and increasing β does not raise lnL); only
        if they hold is the fit reported as AT_BOUNDARY, with the check noted in warnings.
        """
        self.profile_path = ()
        result = super().fit(data, config)
        on_bound = result.params.get("beta", 1.0) <= 1e-6
        if result.status is FitStatus.NOT_CONVERGED and on_bound:
            nll = self.estimation_problem(data).neg_log_lik
            if _bound_kkt(nll, np.array([result.params[k] for k in ("a", "b", "beta")])):
                result = replace(
                    result,
                    status=FitStatus.AT_BOUNDARY,
                    warnings=(
                        *result.warnings,
                        "优化器在 β 下界处未正常终止；已核验边界 KKT 条件成立",
                    ),
                )
        if result.status is FitStatus.AT_BOUNDARY and on_bound:
            result = replace(
                result, warnings=(*result.warnings, "β→0，ISS 退化为 GO（参数即 GO 的 MLE）")
            )
        self.fit_result = result
        if self._prediction_ready():
            self._n = data.n if isinstance(data, EventData) else int(data.counts.sum())
        return result

    def _prediction_ready(self) -> bool:
        """Allow the GO-equivalent closed-boundary estimate, but no other boundary."""
        r = self.fit_result
        return super()._prediction_ready() or bool(
            r is not None
            and r.status is FitStatus.AT_BOUNDARY
            and r.params.get("beta", math.inf) <= 1e-6
            and any("退化为 GO" in warning for warning in r.warnings)
        )

    def predict_next(self, history: EventData):
        """Label valid predictions made with the GO-equivalent boundary estimate."""
        forecast = super().predict_next(history)
        if (
            self._prediction_ready()
            and self.fit_result.status is FitStatus.AT_BOUNDARY
            and forecast.status.value == "ok"
        ):
            return replace(forecast, reason="boundary_estimate: β→0，等同 GO")
        return forecast

    def predict(self, steps: int):
        """Label multi-step forecasts from the GO-equivalent boundary estimate."""
        forecasts = super().predict(steps)
        if self._prediction_ready() and self.fit_result.status is FitStatus.AT_BOUNDARY:
            return [
                replace(f, reason="boundary_estimate: β→0，等同 GO")
                if f.status.value == "ok"
                else f
                for f in forecasts
            ]
        return forecasts

    def estimation_problem(self, data: EventData | GroupedData) -> EstimationProblem:
        """Event likelihood Σ ln λ(tᵢ) − m(T) (eq. 5.29) or grouped Poisson (eq. 5.30).

        Given (b, β), a = n / F(T) for event data (including censoring), and
        a = n / [F(e_K) − F(e_0)] for counts observed only between grouped edges.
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

        def observed_mass(b: float, beta: float) -> float:
            """Normalised expected count over the observed window."""
            start = (
                float(_shape(float(edges[0]), b, beta)) if isinstance(data, GroupedData) else 0.0
            )
            return float(_shape(T, b, beta)) - start

        def profiled(z: np.ndarray) -> float:
            b, beta = np.exp(z)
            f_end = observed_mass(b, beta)
            if not f_end > 0:
                return math.inf
            return nll(np.array([n / f_end, b, beta]))

        z_bounds = [(math.log(1e-8 / T), math.log(1e3 / T)), (math.log(BETA_MIN), math.log(1e6))]

        def profile() -> np.ndarray:
            best = None
            recorded = []
            for scale in (0.3, 1.0, 3.0, 10.0):
                for beta0 in (0.01, 0.1, 1.0, 10.0, 100.0):
                    z0 = np.array([math.log(scale / T), math.log(beta0)])
                    points: list[SolverPathPoint] = []

                    def record(z, points=points):
                        b, beta = np.exp(z)
                        mass = observed_mass(b, beta)
                        params = (float(n / mass) if mass > 0 else math.inf, float(b), float(beta))
                        points.append(SolverPathPoint(params, profiled(z)))

                    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                        if self.record_path:
                            record(z0)
                        r = minimize(
                            profiled,
                            z0,
                            method="L-BFGS-B",
                            bounds=z_bounds,
                            **({"callback": record} if self.record_path else {}),
                        )
                        if self.record_path:
                            record(r.x)
                            if len(points) > 2 and points[-1] == points[-2]:
                                points.pop()
                            recorded.append((r, tuple(points)))
                    if np.isfinite(r.fun) and (best is None or r.fun < best.fun):
                        best = r
            self.profile_path = tuple(
                SolverAttempt(points, r is best, int(r.nit), str(r.message))
                for r, points in recorded
            )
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
            a = n / observed_mass(b, beta)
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
