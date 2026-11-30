"""Seeded NHPP simulations and coverage with explicit fit failures."""

import math
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.special import gammainc, gammaincinv
from scipy.stats import binomtest, norm

from reliabilitylab.data.contracts import from_failure_times
from reliabilitylab.models.base import EstimationProblem, FitResult, FitStatus
from reliabilitylab.models.delayed_s import DelayedS
from reliabilitylab.models.go import GO
from reliabilitylab.models.mo import MO
from reliabilitylab.solvers import default_fit_config
from reliabilitylab.validation.profile import THRESHOLD

_CONFIDENCE = 0.95
_WALD = float(norm.ppf((1 + _CONFIDENCE) / 2))
_MODELS = {"go": GO, "mo": MO, "delayed_s": DelayedS}
SIMULATION_PARAMETERS = {"go": ("a", "b"), "mo": ("lambda0", "theta"), "delayed_s": ("a", "b")}
LABEL = "模拟数据"
METHOD = "按期望累计失效数抽泊松计数，再对独立均匀的累计强度逆变换并排序。"


@dataclass(frozen=True)
class Coverage:
    """Coverage estimate and exact binomial interval with explicit denominator."""

    covered: int
    total: int
    rate: float | None
    lower: float | None
    upper: float | None


@dataclass(frozen=True)
class ParameterSummary:
    """Estimation accuracy for OK fits and both coverage denominators."""

    truth: float
    bias: float | None
    rmse: float | None
    wald_ok: Coverage
    wald_all: Coverage
    profile_ok: Coverage
    profile_all: Coverage
    wald_unavailable_ok: int
    profile_unavailable_ok: int


@dataclass(frozen=True)
class Replication:
    """One simulated fit and parameter-level coverage evidence."""

    seed: str
    n_events: int
    status: str
    reason: str
    estimates: dict[str, float]
    wald_covered: dict[str, bool | None]
    profile_covered: dict[str, bool | None]


@dataclass(frozen=True)
class SimulationReport:
    """Monte Carlo settings, per-replication records, and aggregate accuracy."""

    model: str
    params: dict[str, float]
    horizon: float
    reps: int
    seed: str
    expected_events: float
    statuses: dict[str, int]
    parameters: dict[str, ParameterSummary]
    replications: tuple[Replication, ...]
    label: str = LABEL
    method: str = METHOD


def _distribution(model: str, params: dict[str, float], horizon: float):
    if model not in _MODELS or set(params) != set(SIMULATION_PARAMETERS[model]):
        raise ValueError("模型或参数名无效，支持 go(a,b)、mo(lambda0,theta)、delayed_s(a,b)")
    if (
        not math.isfinite(horizon)
        or horizon <= 0
        or any(not math.isfinite(value) or value <= 0 for value in params.values())
    ):
        raise ValueError("真值参数和观测时长必须是正有限数")
    if model == "mo":
        lam, theta = (params[key] for key in SIMULATION_PARAMETERS[model])
        beta = lam * theta
        if not math.isfinite(beta) or beta <= 0:
            raise ValueError("MO 参数乘积超出可表示范围")
        expected = math.log1p(beta * horizon) / theta

        def inverse(count):
            return np.expm1(theta * count) / beta
    else:
        a, b = (params[key] for key in SIMULATION_PARAMETERS[model])
        if model == "go":
            expected = a * -math.expm1(-b * horizon)

            def inverse(count):
                return -np.log1p(-count / a) / b
        else:
            expected = float(a * gammainc(2, b * horizon))

            def inverse(count):
                return gammaincinv(2, count / a) / b

    if not math.isfinite(expected) or expected <= 0:
        raise ValueError("期望失效数超出可表示范围")
    return expected, inverse


def expected_event_count(model: str, params: dict[str, float], horizon: float) -> float:
    """Validate simulation inputs and calculate the integrated observation intensity."""
    return _distribution(model, params, horizon)[0]


def _coverage(covered: int, total: int) -> Coverage:
    if not total:
        return Coverage(covered, total, None, None, None)
    interval = binomtest(covered, total).proportion_ci(_CONFIDENCE, method="exact")
    return Coverage(covered, total, covered / total, float(interval.low), float(interval.high))


def _profile_contains(
    problem: EstimationProblem, fit: FitResult, index: int, truth: float
) -> bool | None:
    """Invert the profile likelihood test at the true value, without tracing a grid."""
    nuisance = 1 - index
    estimate = fit.params[problem.param_names[nuisance]]
    lower, upper = problem.bounds[nuisance]
    center = math.log(estimate)
    value = np.empty(2)
    value[index] = truth

    def objective(z):
        value[nuisance] = math.exp(z)
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            candidate = float(problem.neg_log_lik(value))
        return candidate if math.isfinite(candidate) else math.inf

    for radius in (8, 16, 32):
        left = max(math.log(lower), center - radius)
        right = min(math.log(upper), center + radius)
        with np.errstate(over="ignore", invalid="ignore"):
            optimum = minimize_scalar(objective, bounds=(left, right), method="bounded")
        if not optimum.success or not math.isfinite(optimum.fun):
            return None
        # If the optimum meets an artificial end of the search, enlarge the domain.
        at_left = optimum.x - left < 1e-4 and left > math.log(lower)
        at_right = right - optimum.x < 1e-4 and right < math.log(upper)
        if not at_left and not at_right:
            return float(optimum.fun) + fit.log_lik <= THRESHOLD
    return None


def simulate(
    model: str,
    params: dict[str, float],
    horizon: float,
    reps: int,
    seed: int,
    *,
    on_step: Callable[[int, int], None] | None = None,
) -> SimulationReport:
    """Generate censored NHPP samples, refit and measure Wald/profile coverage."""
    if type(reps) is not int or reps < 1 or type(seed) is not int or seed < 0:
        raise ValueError("重复次数必须为正整数，随机种子必须为非负整数")
    expected, inverse = _distribution(model, params, horizon)
    records = []
    for index, child in enumerate(np.random.SeedSequence(seed).spawn(reps)):
        run_seed = int(child.generate_state(1, dtype=np.uint64)[0])
        rng = np.random.default_rng(run_seed)
        n = int(rng.poisson(expected))
        record = Replication(
            str(run_seed), n, FitStatus.FAILED.value, "失效数不足以拟合", {}, {}, {}
        )
        if n >= 2:
            observation = np.sort(inverse(rng.uniform(0, expected, size=n)))
            if np.all(np.isfinite(observation)) and np.all(
                (observation > 0) & (observation <= horizon)
            ):
                data = from_failure_times(
                    observation,
                    unit="simulation_time",
                    end_time=horizon,
                )
                fitted_model = _MODELS[model]()
                fit = fitted_model.fit(data, default_fit_config(seed=run_seed))
                wald, profile = {}, {}
                if fit.status is FitStatus.OK:
                    problem = fitted_model.estimation_problem(data)
                    for k, name in enumerate(problem.param_names):
                        truth = params[name]
                        se = (fit.std_err or {}).get(name)
                        wald[name] = (
                            None if se is None else abs(fit.params[name] - truth) <= _WALD * se
                        )
                        profile[name] = _profile_contains(problem, fit, k, truth)
                record = Replication(
                    str(run_seed),
                    n,
                    fit.status.value,
                    "。".join(fit.warnings),
                    fit.params,
                    wald,
                    profile,
                )
            else:
                record = Replication(
                    str(run_seed),
                    n,
                    FitStatus.FAILED.value,
                    "模拟逆变换超出有效观测范围",
                    {},
                    {},
                    {},
                )
        records.append(record)
        if on_step is not None:
            on_step(index + 1, reps)

    statuses = dict(Counter(record.status for record in records))
    ok = [record for record in records if record.status == FitStatus.OK]
    parameters = {}
    for name, truth in params.items():
        errors = [record.estimates[name] - truth for record in ok]
        wald = sum(record.wald_covered[name] is True for record in ok)
        profile = sum(record.profile_covered[name] is True for record in ok)
        parameters[name] = ParameterSummary(
            truth,
            float(np.mean(errors)) if errors else None,
            float(np.sqrt(np.mean(np.square(errors)))) if errors else None,
            _coverage(wald, len(ok)),
            _coverage(wald, reps),
            _coverage(profile, len(ok)),
            _coverage(profile, reps),
            sum(record.wald_covered[name] is None for record in ok),
            sum(record.profile_covered[name] is None for record in ok),
        )
    return SimulationReport(
        model, params, horizon, reps, str(seed), expected, statuses, parameters, tuple(records)
    )
