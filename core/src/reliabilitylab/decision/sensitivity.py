"""How the required test time moves with the target reliability (H4 companion)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from reliabilitylab.data.contracts import EventData
from reliabilitylab.decision.conclusion import (
    _MODELS,
    SUPPORTED,
    _delta_interval,
    _Evaluator,
    _missing_reason,
)
from reliabilitylab.models.base import FitStatus
from reliabilitylab.solvers import default_fit_config

KEY = "time_to_target_reliability"


@dataclass(frozen=True)
class SensitivityPoint:
    """Wait for one target; ``wait`` is ``None`` when the target is unreachable."""

    target: float
    wait: float | None
    lower: float | None
    upper: float | None
    note: str


@dataclass(frozen=True)
class SensitivityCurve:
    """Required test time over a grid of target reliabilities, one model, one fit."""

    model: str
    mission: float
    unit: str
    points: tuple[SensitivityPoint, ...]


def target_grid(count: int = 25) -> tuple[float, ...]:
    """Targets from 0.5 to 0.999, evenly spaced in log(1 − R)."""
    if count < 2:
        raise ValueError("at least two targets are required")
    low, high = math.log(1 - 0.5), math.log(1 - 0.999)
    return tuple(1 - math.exp(low + (high - low) * i / (count - 1)) for i in range(count))


def sensitivity_curve(
    data: EventData, model: str, *, mission: float, targets: Sequence[float] | None = None
) -> SensitivityCurve:
    """Evaluate the wait for every target from a single fit on all observations.

    Only the delta interval is given: it is cheap per target. Where it does not
    exist the limits are ``None`` with the reason, exactly as on the card.
    """
    if not isinstance(data, EventData):
        raise ValueError("敏感性曲线只支持事件数据")
    key = model.strip().upper()
    if key not in SUPPORTED:
        raise ValueError(f"{model} 不在结论卡能力表内；只支持 {'、'.join(SUPPORTED)}")
    if not math.isfinite(mission) or mission <= 0:
        raise ValueError("mission 必须是正的有限值")
    grid = tuple(target_grid() if targets is None else targets)
    if not grid or any(not 0 < value < 1 for value in grid):
        raise ValueError("目标可靠度必须在 (0, 1) 内")
    instance = _MODELS[key]()
    fit = instance.fit(data, default_fit_config(0))
    if fit.status is not FitStatus.OK:
        raise ValueError(f"{key} 拟合状态 {fit.status.value}，不出敏感性曲线")
    points = []
    for target in grid:
        evaluator = _Evaluator(
            instance,
            fit,
            data,
            mission=mission,
            target_reliability=target,
            target_intensity=None,
        )
        values = evaluator.values()
        wait = evaluator.value(KEY, values)
        interval, note = _delta_interval(evaluator, KEY, values, fit.covariance)
        if wait is None:
            note = _missing_reason(evaluator, KEY)
        lower, upper = interval if interval is not None else (None, None)
        points.append(SensitivityPoint(target, wait, lower, upper, note))
    return SensitivityCurve(key, float(mission), data.unit, tuple(points))
