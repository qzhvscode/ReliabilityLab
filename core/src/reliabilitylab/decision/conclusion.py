"""H4 reliability conclusion card: quantities, delta intervals and bootstrap.

Every number is a function of the fitted parameters and the observation window:
the end of observation is ``T = EventData.end_time`` and ``n`` failures were seen.
The card is a release decision, so it uses **all** observations up to ``T`` and is
never fed into an evaluation ranking.

Two 95% intervals are reported side by side:

* delta method — ``Var(g) = ∇gᵀ Cov_θ ∇g`` with a numerical gradient, computed on
  the log scale for positive quantities and on the logit scale for reliability so
  that the limits stay inside the legal range;
* parametric bootstrap — the data are regenerated with the *same* observation
  scheme (time- or failure-censored), the model is refitted and the quantity is
  recomputed. Failed groups are counted, never silently dropped.

A quantity that does not exist (MO has no finite remaining-failure count, a target
may be unreachable) is ``None`` with a reason. A limit that does not exist is
``None``; search bounds and bootstrap extremes are never reported as estimates.
"""

from __future__ import annotations

import math
import time
from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np
from scipy.optimize import brentq

from reliabilitylab.data.contracts import EventData, from_failure_times
from reliabilitylab.models.base import FitResult, FitStatus, ReliabilityModel
from reliabilitylab.models.go import GO
from reliabilitylab.models.iss import ISS
from reliabilitylab.models.jm import JM
from reliabilitylab.models.mo import MO
from reliabilitylab.models.nhpp import NHPP
from reliabilitylab.solvers import default_fit_config

SUPPORTED = ("JM", "GO", "MO", "ISS")
"""Models with a conclusion card; ARIMA, GM11, BP and SVR have none (capability table)."""

Z95 = 1.959963984540054
"""Two-sided 95% normal quantile."""

DEFAULT_BOOTSTRAP = 200
MAX_BOOTSTRAP = 1000
MIN_BOOTSTRAP_VALUES = 10
BOOTSTRAP_WARN_SHARE = 0.2

_MODELS: dict[str, type[ReliabilityModel]] = {"JM": JM, "GO": GO, "MO": MO, "ISS": ISS}

LABELS = {
    "remaining_failures": "剩余错误数",
    "current_intensity": "当前失效强度",
    "mission_reliability": "任务可靠度 R(Δ|T)",
    "time_to_target_reliability": "达到目标可靠度所需测试时间",
    "time_to_target_intensity": "达到目标强度所需测试时间",
}

RELIABILITY_NOTE = "结论只在本模型假设成立时才有意义"


@dataclass(frozen=True)
class Quantity:
    """One conclusion quantity with both interval flavours."""

    key: str
    label: str
    unit: str
    value: float | None
    delta: tuple[float | None, float | None] | None
    bootstrap: tuple[float | None, float | None] | None
    note: str


@dataclass(frozen=True)
class ConclusionCard:
    """Release-decision card for one model fitted on all observations."""

    dataset: str
    model: str
    status: str
    n: int
    end_time: float
    censored: bool
    mission: float
    target_reliability: float | None
    target_intensity: float | None
    quantities: tuple[Quantity, ...]
    bootstrap_b: int
    bootstrap_failed: int
    seed: int
    assumptions: tuple[str, ...]
    warnings: tuple[str, ...]
    bootstrap_elapsed_s: float = 0.0
    """Wall-clock seconds spent in the parametric bootstrap (for the API's ``elapsed_s``)."""


class _Evaluator:
    """Evaluate every quantity from a parameter vector of one fitted model."""

    def __init__(
        self,
        model: ReliabilityModel,
        fit: FitResult,
        data: EventData,
        *,
        mission: float,
        target_reliability: float | None,
        target_intensity: float | None,
    ) -> None:
        self.model = model
        self.kind = model.name.upper()
        self.fit = fit
        self.names = tuple(fit.params)
        self.end_time = float(data.end_time)
        self.n = data.n
        self.unit = data.unit
        self.mission = float(mission)
        self.target_reliability = target_reliability
        self.target_intensity = target_intensity

    def keys(self) -> tuple[str, ...]:
        keys = ["remaining_failures", "current_intensity", "mission_reliability"]
        if self.target_reliability is not None:
            keys.append("time_to_target_reliability")
        if self.target_intensity is not None:
            keys.append("time_to_target_intensity")
        return tuple(keys)

    def values(self) -> tuple[float, ...]:
        return tuple(float(self.fit.params[name]) for name in self.names)

    def _bind(self, values: Sequence[float]) -> dict[str, float]:
        if len(values) != len(self.names):
            raise ValueError("parameter vector has the wrong length")
        params = {name: float(value) for name, value in zip(self.names, values, strict=True)}
        if not all(math.isfinite(value) for value in params.values()):
            raise ValueError("non-finite parameter")
        # The model reads parameters from ``fit_result``; keeping the status OK
        # makes the same formulas available for perturbed vectors.
        self.model.fit_result = replace(self.fit, params=params, status=FitStatus.OK)
        return params

    def value(self, key: str, values: Sequence[float]) -> float | None:
        """Quantity for one parameter vector; ``None`` when it does not exist."""
        if key not in self.keys():
            return None
        try:
            params = self._bind(values)
            result = self._compute(key, params)
        except (ValueError, OverflowError, ZeroDivisionError):
            return None
        if result is None or not math.isfinite(result):
            return None
        return float(result)

    def _compute(self, key: str, params: dict[str, float]) -> float | None:
        if self.kind == "JM":
            return self._jm(key, params)
        return self._nhpp(key, params)

    def _nhpp(self, key: str, params: dict[str, float]) -> float | None:
        if key == "remaining_failures":
            if self.kind == "MO":
                # m(∞) = ∞: the expected number of remaining failures has no finite value.
                return None
            remaining = params["a"] - self.model.mean_value(self.end_time)
            return remaining if remaining > 0 else None
        if key == "current_intensity":
            return self.model.intensity(self.end_time)
        if key == "mission_reliability":
            return self.model.reliability(self.mission, self.end_time)
        if key == "time_to_target_reliability":
            if self.kind == "GO":
                return self._go_time_to_reliability(params)
            return self.numeric_time(key)
        if key == "time_to_target_intensity":
            if self.kind == "GO":
                return self._go_time_to_intensity(params)
            return self.numeric_time(key)
        raise ValueError(f"unknown quantity {key}")

    def _go_time_to_reliability(self, params: dict[str, float]) -> float | None:
        """τ = (1/b)·ln[a(1−e^(−bΔ))/(−ln R*)] − T, textbook inverse of the mean."""
        target = self.target_reliability
        if target is None or not 0 < target < 1:
            return None
        a, b = params["a"], params["b"]
        if a <= 0 or b <= 0 or self.mission <= 0:
            return None
        ratio = a * (-math.expm1(-b * self.mission)) / (-math.log(target))
        if ratio <= 0:
            return None
        return max(0.0, math.log(ratio) / b - self.end_time)

    def _go_time_to_intensity(self, params: dict[str, float]) -> float | None:
        """τ = (1/b)·ln(ab/λ*) − T for GO's exponential intensity."""
        target = self.target_intensity
        if target is None or target <= 0:
            return None
        a, b = params["a"], params["b"]
        if a <= 0 or b <= 0:
            return None
        return max(0.0, math.log(a * b / target) / b - self.end_time)

    def numeric_time(self, key: str) -> float | None:
        """Generic one-dimensional solve; bracket expands multiplicatively (log scale).

        ``𝒇(0) ≤ 0`` means the target is already met. If no sign change is found
        before the expansion limit, the target is treated as unreachable and
        ``None`` is returned — the search bound is never used as a value.
        """
        if key == "time_to_target_reliability":
            target = self.target_reliability
            if target is None or not 0 < target < 1 or self.mission <= 0:
                return None
            required = -math.log(target)

            def objective(tau: float) -> float:
                return (
                    self.model.mean_value(self.end_time + tau + self.mission)
                    - self.model.mean_value(self.end_time + tau)
                    - required
                )

        elif key == "time_to_target_intensity":
            target = self.target_intensity
            if target is None or target <= 0:
                return None

            def objective(tau: float) -> float:
                return self.model.intensity(self.end_time + tau) - target

        else:
            raise ValueError(key)

        if objective(0.0) <= 0:
            return 0.0
        low = 0.0
        high = max(self.end_time, self.mission, 1.0) * 1e-3
        limit = 1e12 * max(self.end_time, self.mission, 1.0)
        for _ in range(400):
            if objective(high) <= 0:
                root = brentq(objective, low, high, xtol=1e-13 * max(1.0, high), rtol=1e-14)
                return float(max(0.0, root))
            low, high = high, high * 1.6
            if high > limit:
                return None
        return None

    def _jm(self, key: str, params: dict[str, float]) -> float | None:
        remaining = params["N0"] - self.n
        if remaining <= 0:
            return None
        if key == "remaining_failures":
            return remaining
        if key == "current_intensity":
            return params["phi"] * remaining
        if key == "mission_reliability":
            return math.exp(-params["phi"] * remaining * self.mission)
        if key == "time_to_target_reliability":
            target = self.target_reliability
            if target is None or not 0 < target < 1 or self.mission <= 0:
                return None
            bound = -math.log(target) / (params["phi"] * self.mission)
            return self._jm_wait(params, remaining, bound)
        if key == "time_to_target_intensity":
            target = self.target_intensity
            if target is None or target <= 0:
                return None
            return self._jm_wait(params, remaining, target / params["phi"])
        raise ValueError(f"unknown quantity {key}")

    def _jm_wait(self, params: dict[str, float], remaining: float, bound: float) -> float | None:
        """Expected wait until the integer number of removals meets ``remaining ≤ bound``.

        JM changes intensity only at failure times: ``k`` is the smallest
        non-negative integer with ``N₀ − n − k ≤ bound`` and the wait is
        ``Σ_{j<k} 1/[φ(N₀ − n − j)]``. ``k`` is an integer while ``N₀`` is a
        continuous estimate, so the result is an expected time, not an exact one.
        """
        gap = remaining - bound
        steps = max(0, math.ceil(gap - 1e-9 * max(1.0, abs(gap))))
        if remaining - steps < 0:
            return None
        if steps > 1_000_000:
            return None
        total = 0.0
        for j in range(steps):
            rate = params["phi"] * (remaining - j)
            if rate <= 0:
                return None
            total += 1.0 / rate
        return total


def _transform(kind: str, value: float) -> float | None:
    if kind == "logit":
        if not 0 < value < 1:
            return None
        return math.log(value / (1 - value))
    if kind == "log":
        if value <= 0:
            return None
        return math.log(value)
    return value


def _inverse(kind: str, value: float) -> float:
    if kind == "logit":
        return 1.0 / (1.0 + math.exp(-value))
    if kind == "log":
        return math.exp(value)
    return value


TRANSFORMS = {
    "remaining_failures": "log",
    "current_intensity": "log",
    "mission_reliability": "logit",
    "time_to_target_reliability": "log",
    "time_to_target_intensity": "log",
}


def _delta_interval(
    evaluator: _Evaluator,
    key: str,
    values: Sequence[float],
    covariance: Sequence[Sequence[float]] | None,
) -> tuple[tuple[float, float] | None, str]:
    """Delta-method interval on the transformed scale, with the reason when unavailable."""
    if covariance is None:
        return None, "delta 区间不可用：协方差矩阵不可用"
    value = evaluator.value(key, values)
    if value is None:
        return None, "delta 区间不可用：没有点估计"
    if key.startswith("time_to_target") and value <= 0:
        return None, "delta 区间不适用：点估计在边界上（已达标）"
    transform = TRANSFORMS[key]
    centre = _transform(transform, value)
    if centre is None:
        return None, "delta 区间不适用：点估计在变换尺度的边界上"
    gradient = np.empty(len(values))
    for index, parameter in enumerate(values):
        feasible = (evaluator.n - 1 + 1e-9) if evaluator.names[index] == "N0" else 0.0
        # A relative step in log-parameter space. An absolute step of 1e-5 is
        # 29% of sys1's b = 3.48e-5 and biases the gradient; θ·e^(±h) keeps the
        # same *relative* perturbation at every scale and cannot leave θ > 0.
        if parameter > 0:
            log_step = 1e-5
            for _ in range(8):
                up_value = parameter * math.exp(log_step)
                down_value = parameter * math.exp(-log_step)
                if down_value > feasible and math.isfinite(up_value):
                    break
                log_step /= 10
            else:
                return None, "delta 区间不可用：参数贴近可行域边界"
            denominator = up_value - down_value
        else:
            up_value = parameter + 1e-5
            down_value = parameter - 1e-5
            denominator = up_value - down_value
            if down_value <= feasible:
                return None, "delta 区间不可用：参数贴近可行域边界"
        up = list(values)
        down = list(values)
        up[index] = up_value
        down[index] = down_value
        upper = evaluator.value(key, up)
        lower = evaluator.value(key, down)
        if upper is None or lower is None:
            return None, "delta 区间不可用：数值梯度落到不可行点"
        start = _transform(transform, lower)
        end = _transform(transform, upper)
        if start is None or end is None:
            return None, "delta 区间不可用：数值梯度落到变换边界"
        gradient[index] = (end - start) / denominator
    matrix = np.asarray(covariance, dtype=float)
    variance = float(gradient @ matrix @ gradient)
    if not math.isfinite(variance) or variance < 0:
        return None, "delta 区间不可用：方差非有限或为负"
    width = Z95 * math.sqrt(variance)
    if not math.isfinite(width):
        return None, "delta 区间不可用：区间宽度非有限"
    if 2 * width > math.log(1e12):
        # exp(±633) is already 10^±275; such an "interval" is not a usable statement.
        return (
            None,
            f"delta 区间跨约 {2 * width / math.log(10):.0f} 个数量级："
            "该量在本数据上几乎不可辨识，不给数值",
        )
    lower = _inverse(transform, centre - width)
    upper = _inverse(transform, centre + width)
    note = ""
    if lower > 0 and upper / lower > 1e6:
        note = (
            f"delta 区间跨约 {math.log10(upper / lower):.0f} 个数量级："
            "该量在本数据上几乎不可辨识，区间只说明量级"
        )
    return (lower, upper), note


def _simulate(
    kind: str,
    fit: FitResult,
    data: EventData,
    rng: np.random.Generator,
) -> EventData | None:
    """Regenerate data with the same observation scheme; ``None`` means a failed group."""
    model = _MODELS[kind]()
    model.fit_result = replace(fit, status=FitStatus.OK)
    times = [float(value) for value in data.times]
    censored = data.end_time > times[-1]
    if kind == "JM":
        return _simulate_jm(model, fit.params, data, rng, censored)
    return _simulate_nhpp(model, fit.params, data, rng, censored)


def _simulate_nhpp(
    model: ReliabilityModel,
    params: dict[str, float],
    data: EventData,
    rng: np.random.Generator,
    censored: bool,
) -> EventData | None:
    if not isinstance(model, NHPP):
        return None
    end = float(data.end_time)
    bounded = "a" in params
    if censored:
        mass = model.mean_value(end)
        if not math.isfinite(mass) or mass <= 0:
            return None
        count = int(rng.poisson(mass))
        if count == 0:
            return None
        # m(t_i) are the order statistics of ``count`` uniforms on [0, m(T)];
        # inverting m gives independent draws from λ(t)/m(T) on [0, T].
        marks = np.sort(rng.uniform(0.0, mass, count))
        sampled = [model.inverse_mean(float(mark)) for mark in marks]
        if any(value is None or not math.isfinite(value) for value in sampled):
            return None
        return from_failure_times(sampled, end_time=end, unit=data.unit)

    marks = 0.0
    sampled = []
    for _ in range(data.n):
        marks += float(rng.exponential(1.0))
        if bounded and marks >= params["a"]:
            return None
        value = model.inverse_mean(marks)
        if value is None or not math.isfinite(value):
            return None
        sampled.append(value)
    return from_failure_times(sampled, unit=data.unit)


def _simulate_jm(
    model: ReliabilityModel,
    params: dict[str, float],
    data: EventData,
    rng: np.random.Generator,
    censored: bool,
) -> EventData | None:
    n0, phi = params["N0"], params["phi"]
    if phi <= 0:
        return None
    if censored:
        end = float(data.end_time)
        sampled = []
        cumulative = 0.0
        index = 1
        while True:
            rate = phi * (n0 - index + 1)
            if rate <= 0:
                break
            cumulative += float(rng.exponential(1.0 / rate))
            if cumulative > end:
                break
            sampled.append(cumulative)
            index += 1
        if not sampled:
            return None
        return from_failure_times(sampled, end_time=end, unit=data.unit)

    sampled = []
    cumulative = 0.0
    for index in range(1, data.n + 1):
        rate = phi * (n0 - index + 1)
        if rate <= 0:
            return None
        cumulative += float(rng.exponential(1.0 / rate))
        sampled.append(cumulative)
    return from_failure_times(sampled, unit=data.unit)


def _bootstrap_interval(
    values: Sequence[float],
    total: int,
    unreachable: int,
    key: str,
) -> tuple[tuple[float, float] | None, str]:
    """Percentiles of the bootstrap distribution; unreachable waits are +∞.

    A failed target is not a missing value: it means τ = ∞, which belongs to the
    right tail. Treating those groups as +∞ keeps the upper limit honest — if
    more than 2.5% of the successful groups cannot reach the target, the 97.5%
    quantile *is* infinity and the upper limit is ``None``.
    """
    if total <= 0:
        return None, "bootstrap 没有有效组，不给区间"
    finite = len(values)
    if finite < MIN_BOOTSTRAP_VALUES:
        return None, f"bootstrap 有效样本仅 {finite} 组，不给区间"
    if unreachable and key.startswith("time_to_target"):
        # Percentile p of the mixture: the (p·total)-th order statistic of the
        # finite values, i.e. percentile p·total/finite of that subset.
        lower_rank = 2.5 * total / finite
        if lower_rank >= 100:
            return None, f"bootstrap 全部 {total} 组达不到目标，不给区间"
        lower = float(np.percentile(values, lower_rank))
        if unreachable / total > 0.025:
            return (lower, None), f"上端不存在：{unreachable}/{total} 组达不到目标"
        upper = float(np.percentile(values, min(97.5 * total / finite, 100.0)))
        return (lower, upper), f"{unreachable}/{total} 组达不到目标，按 +∞ 计入上端"
    lower, upper = np.percentile(np.asarray(values, dtype=float), [2.5, 97.5])
    return (float(lower), float(upper)), ""


def _bootstrap(
    kind: str,
    fit: FitResult,
    data: EventData,
    keys: Sequence[str],
    *,
    b: int,
    seed: int,
    mission: float,
    target_reliability: float | None,
    target_intensity: float | None,
) -> tuple[dict[str, list[float]], int, dict[str, int], dict[str, int], float]:
    """Parametric bootstrap; returns samples, failures, missing, unreachable and seconds."""
    started = time.perf_counter()
    rng = np.random.default_rng(seed)
    samples: dict[str, list[float]] = {key: [] for key in keys}
    missing = {key: 0 for key in keys}
    unreachable = {key: 0 for key in keys}
    failed = 0
    for _ in range(b):
        regenerated = _simulate(kind, fit, data, rng)
        if regenerated is None:
            failed += 1
            continue
        model = _MODELS[kind]()
        result = model.fit(regenerated, default_fit_config(0))
        if result.status is not FitStatus.OK:
            failed += 1
            continue
        evaluator = _Evaluator(
            model,
            result,
            regenerated,
            mission=mission,
            target_reliability=target_reliability,
            target_intensity=target_intensity,
        )
        values = evaluator.values()
        for key in keys:
            value = evaluator.value(key, values)
            if value is None:
                if key.startswith("time_to_target"):
                    # τ = ∞: a right-tail event, not a missing observation.
                    unreachable[key] += 1
                else:
                    missing[key] += 1
            else:
                samples[key].append(value)
    elapsed = time.perf_counter() - started
    return samples, failed, missing, unreachable, elapsed


def _unit(key: str, unit: str) -> str:
    if key == "remaining_failures":
        return "个"
    if key == "mission_reliability":
        return ""
    if key == "current_intensity":
        return f"1/{unit}"
    return unit


def _missing_reason(evaluator: _Evaluator, key: str) -> str:
    if key == "remaining_failures" and evaluator.kind == "MO":
        return "不适用：m(∞)=∞，MO 的期望累积失效数没有上界"
    if key.startswith("time_to_target"):
        if evaluator.kind == "JM":
            return "达不到：需要排除的错误数超过 N₀−n"
        return "达不到：在搜索范围内没有解"
    return "不可得：该量在当前估计下没有有限正值"


def conclusion_card(
    data: EventData,
    model: str,
    *,
    mission: float,
    dataset: str = "unnamed",
    target_reliability: float | None = 0.9,
    target_intensity: float | None = None,
    bootstrap: int = DEFAULT_BOOTSTRAP,
    seed: int = 0,
    fit: FitResult | None = None,
) -> ConclusionCard:
    """Build the H4 conclusion card for one classical model on event data.

    Args:
        data: failure events and the observation end ``T``.
        model: ``JM``, ``GO``, ``MO`` or ``ISS``; other models raise ``ValueError``.
        mission: mission length Δ in the data unit, must be positive.
        dataset: name recorded on the card.
        target_reliability: target ``R*`` in (0, 1) for the reliability wait; ``None`` skips it.
        target_intensity: target ``λ*`` for the intensity wait; ``None`` skips it.
        bootstrap: number of parametric bootstrap groups, 1…1000.
        seed: bootstrap seed, recorded on the card.
        fit: an existing fit on ``data``; refitted when omitted.

    Raises:
        ValueError: non-event data, unsupported model, invalid options, or a fit
            whose status is not OK (a non-OK model gets no conclusion card).
    """
    if not isinstance(data, EventData):
        raise ValueError("结论卡只支持事件数据 EventData；分组数据没有失效时刻")
    key = model.strip().upper()
    if key not in SUPPORTED:
        raise ValueError(f"{model} 不在结论卡能力表内；只支持 {'、'.join(SUPPORTED)}")
    if not math.isfinite(mission) or mission <= 0:
        raise ValueError("mission 必须是正的有限值")
    if not 1 <= bootstrap <= MAX_BOOTSTRAP:
        raise ValueError(f"bootstrap 次数须在 1–{MAX_BOOTSTRAP} 之间")
    if target_reliability is not None and not 0 < target_reliability < 1:
        raise ValueError("target_reliability 必须在 (0, 1) 内")
    if target_intensity is not None and target_intensity <= 0:
        raise ValueError("target_intensity 必须为正")
    if data.n < 2:
        raise ValueError("结论卡至少需要 2 个失效观测")

    instance = _MODELS[key]()
    result = fit if fit is not None else instance.fit(data, default_fit_config(seed))
    if result.status is not FitStatus.OK:
        reason = "；".join(result.warnings) or "无更多说明"
        raise ValueError(f"{key} 拟合状态 {result.status.value}，不出结论卡：{reason}")

    evaluator = _Evaluator(
        instance,
        result,
        data,
        mission=mission,
        target_reliability=target_reliability,
        target_intensity=target_intensity,
    )
    parameters = evaluator.values()
    keys = evaluator.keys()
    samples, failed, missing, unreachable, elapsed = _bootstrap(
        key,
        result,
        data,
        keys,
        b=bootstrap,
        seed=seed,
        mission=mission,
        target_reliability=target_reliability,
        target_intensity=target_intensity,
    )

    quantities = []
    for item in keys:
        value = evaluator.value(item, parameters)
        delta, delta_note = _delta_interval(evaluator, item, parameters, result.covariance)
        boot, boot_note = _bootstrap_interval(
            samples[item], bootstrap - failed, unreachable[item], item
        )
        notes = []
        if value is None:
            # An inapplicable quantity has no point estimate, so its intervals are
            # not "missing" — the reason above is the whole explanation.
            notes.append(_missing_reason(evaluator, item))
        else:
            if delta_note:
                notes.append(delta_note)
            if boot_note:
                notes.append(boot_note)
            if missing[item]:
                notes.append(f"bootstrap 有 {missing[item]} 组未得到该量")
        quantities.append(
            Quantity(
                key=item,
                label=LABELS[item],
                unit=_unit(item, data.unit),
                value=value,
                delta=delta,
                bootstrap=boot,
                note="；".join(notes),
            )
        )

    warnings = list(result.warnings)
    share = failed / bootstrap if bootstrap else 0.0
    if share > BOOTSTRAP_WARN_SHARE:
        warnings.append(
            f"bootstrap 区间不可靠：{failed}/{bootstrap} 组拟合失败"
            f"（{share:.0%}，超过 {BOOTSTRAP_WARN_SHARE:.0%}）"
        )
    card = model_card_assumptions(instance)
    return ConclusionCard(
        dataset=dataset,
        model=key,
        status=result.status.value,
        n=data.n,
        end_time=float(data.end_time),
        censored=bool(data.end_time > float(data.times[-1])),
        mission=float(mission),
        target_reliability=target_reliability,
        target_intensity=target_intensity,
        quantities=tuple(quantities),
        bootstrap_b=bootstrap,
        bootstrap_failed=failed,
        seed=seed,
        assumptions=tuple(card) + (RELIABILITY_NOTE,),
        warnings=tuple(warnings),
        bootstrap_elapsed_s=elapsed,
    )


def model_card_assumptions(model: ReliabilityModel) -> tuple[str, ...]:
    """Model assumptions plus the removal policy the conclusion relies on."""
    card = model.describe()
    extra = ("结论卡基于全部观测数据（截至 T），不参与评测排名",)
    return tuple(card.assumptions) + extra


def time_to_target(
    key: str,
    model: ReliabilityModel,
    data: EventData,
    *,
    mission: float,
    target: float,
) -> float | None:
    """Generic one-dimensional solve, used to cross-check the GO closed form.

    This deliberately bypasses the closed-form branch: it always expands the
    bracket and calls a root finder, so a test can compare the two paths.
    """
    fit = model.fit_result
    if fit is None or fit.status is not FitStatus.OK:
        raise ValueError("model is not fitted")
    evaluator = _Evaluator(
        model,
        fit,
        data,
        mission=mission,
        target_reliability=target if key.endswith("reliability") else None,
        target_intensity=target if key.endswith("intensity") else None,
    )
    if model.name.upper() == "JM":
        raise ValueError("JM changes intensity only at failure times; no continuous root")
    return evaluator.numeric_time(key)


__all__ = [
    "DEFAULT_BOOTSTRAP",
    "MAX_BOOTSTRAP",
    "SUPPORTED",
    "ConclusionCard",
    "Quantity",
    "conclusion_card",
    "time_to_target",
]
