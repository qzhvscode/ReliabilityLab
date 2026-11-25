"""Admission tests: what a model must satisfy before it may enter any ranking.

The checks encode the project's red lines as behaviour that can be observed from the
outside. Passing them does not make a model good; failing one makes it ineligible.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from reliabilitylab.data.contracts import EventData, from_failure_times, from_intervals
from reliabilitylab.models.base import (
    FitResult,
    FitStatus,
    IntervalForecast,
    ModelCard,
    PredStatus,
    ReliabilityModel,
)
from reliabilitylab.solvers import default_fit_config


@dataclass(frozen=True)
class Check:
    """One observed behaviour; ``skipped`` when the model does not claim the feature."""

    code: str
    title: str
    passed: bool
    detail: str = ""
    skipped: bool = False


@dataclass(frozen=True)
class AdmissionReport:
    """All checks for one candidate; admitted only when none failed."""

    model: str
    checks: tuple[Check, ...]

    @property
    def admitted(self) -> bool:
        return all(item.passed for item in self.checks)


def reference_data() -> EventData:
    """A fixed growth data set: 80 failures from a known GO process (a=120, b=0.01)."""
    rng = np.random.default_rng(20261125)
    marks = np.cumsum(rng.exponential(1.0, 80))
    marks = marks[marks < 115]
    return from_failure_times([-math.log1p(-m / 120) / 0.01 for m in marks], unit="h")


def s_shaped_data() -> EventData:
    """A fixed S-shaped data set: delayed S process (a=120, b=0.03), 80 failures."""
    rng = np.random.default_rng(20261126)
    marks = np.cumsum(rng.exponential(1.0, 80))
    marks = marks[marks < 115]
    times = []
    for mark in marks:
        low, high = 0.0, 1e4
        for _ in range(200):
            mid = (low + high) / 2
            if 120 * (1 - (1 + 0.03 * mid) * math.exp(-0.03 * mid)) < mark:
                low = mid
            else:
                high = mid
        times.append(low)
    return from_failure_times(times, unit="h")


class _Failed(Exception):
    pass


class _Skipped(Exception):
    pass


def _require(condition: bool, detail: str) -> None:
    if not condition:
        raise _Failed(detail)


def _finite_params(fit: FitResult) -> bool:
    return bool(fit.params) and all(math.isfinite(v) for v in fit.params.values())


def _same(first: IntervalForecast, second: IntervalForecast) -> bool:
    return first.status is second.status and first.point == second.point


def admit(factory: Callable[[], ReliabilityModel]) -> AdmissionReport:
    """Run every check on a fresh model built by ``factory``."""
    config = default_fit_config(0)
    data = half = reference_data()
    name = getattr(factory, "__name__", "model")
    checks: list[Check] = []

    def run(code: str, title: str, body: Callable[[], None]) -> bool:
        try:
            body()
        except _Skipped as exc:
            checks.append(Check(code, title, True, str(exc), skipped=True))
        except _Failed as exc:
            checks.append(Check(code, title, False, str(exc)))
            return False
        except Exception as exc:  # noqa: BLE001 - a crash is a failed check
            checks.append(Check(code, title, False, f"{type(exc).__name__}: {exc}"))
            return False
        else:
            checks.append(Check(code, title, True))
        return True

    def interface() -> None:
        model = factory()
        _require(isinstance(model, ReliabilityModel), "必须继承 ReliabilityModel")
        _require(isinstance(getattr(model, "name", None), str) and bool(model.name), "缺少 name")
        _require(model.family in ("classical", "ai", "timeseries"), "family 取值不合法")
        _require(isinstance(model.describe(), ModelCard), "describe 必须返回 ModelCard")

    if not run("interface", "接口完整", interface):
        return AdmissionReport(str(name), tuple(checks))
    name = factory().name
    fitted = factory()
    fit = None

    def fits() -> None:
        nonlocal data, half, fitted, fit
        tried = []
        for label, sample in (("增长", reference_data()), ("S 型", s_shaped_data())):
            for n in (50, 70):
                data, half = sample, from_failure_times(sample.times[:n], unit=sample.unit)
                fitted = factory()
                fit = fitted.fit(half, config)
                _require(isinstance(fit, FitResult), "fit 必须返回 FitResult")
                if fit.status is FitStatus.OK:
                    _require(_finite_params(fit), "状态为 OK 但参数为空或非有限")
                    return
                _require(bool(fit.warnings), f"状态 {fit.status.value} 没有给出原因")
                tried.append(f"{label} {n} 点：{fit.status.value}")
        # Without one successful fit none of the remaining checks would see a forecast.
        raise _Failed("参考数据上都不能拟合成功（" + "；".join(tried) + "）")

    if not run("fit", "参考数据上能拟合，且返回明确状态与有限参数", fits):
        return AdmissionReport(name, tuple(checks))
    size = half.n

    def deterministic() -> None:
        again = factory()
        other = again.fit(half, config)
        _require(other.status is fit.status and other.params == fit.params, "两次拟合结果不同")
        _require(_same(again.predict_next(half), fitted.predict_next(half)), "两次预测结果不同")

    def explicit_failure() -> None:
        for label, sample in (
            ("只有 2 个间隔", from_intervals([1.0, 2.0], unit="h")),
            ("间隔全部相同", from_intervals([5.0] * 12, unit="h")),
        ):
            model = factory()
            result = model.fit(sample, config)
            _require(isinstance(result, FitResult), f"{label}：没有返回 FitResult")
            if result.status is FitStatus.OK:
                _require(_finite_params(result), f"{label}：状态 OK 但参数非有限")
                continue
            _require(bool(result.warnings), f"{label}：失败但没有原因")
            forecast = model.predict_next(sample)
            _require(
                forecast.status is not PredStatus.OK or "boundary_estimate" in forecast.reason,
                f"{label}：拟合状态 {result.status.value}，却给出了 OK 的预测",
            )

    def unfitted() -> None:
        forecast = factory().predict_next(half)
        _require(forecast.status is not PredStatus.OK, "没有拟合就给出了预测")

    def no_lookahead() -> None:
        before = half.times.copy()
        first = fitted.predict_next(half)
        params = dict(fit.params)
        fitted.predict_next(from_failure_times(data.times[: size + 8], unit=data.unit))
        _require(_same(first, fitted.predict_next(half)), "用更长的历史预测之后，原预测改变了")
        _require(dict(fitted.fit_result.params) == params, "预测改变了已拟合的参数")
        _require(bool(np.array_equal(before, half.times)), "修改了输入数据")
        _require(first.index == half.n + 1, "预测序号应为历史长度加一")

    def finite_forecasts() -> None:
        for n in (size, size + 4, size + 8):
            forecast = fitted.predict_next(from_failure_times(data.times[:n], unit=data.unit))
            _require(isinstance(forecast, IntervalForecast), "必须返回 IntervalForecast")
            if forecast.status is PredStatus.OK:
                _require(
                    forecast.point is not None and math.isfinite(forecast.point),
                    "状态 OK 但点预测为空或非有限",
                )
        path = fitted.predict(3)
        _require(len(path) == 3, "predict(steps) 必须返回 steps 个预测")

    def mean_function() -> None:
        if not (hasattr(fitted, "mean_value") and hasattr(fitted, "intensity")):
            raise _Skipped("未提供均值函数")
        end = float(half.end_time)
        grid = np.linspace(0.0, 1.5 * end, 60)
        mean = np.array([fitted.mean_value(float(t)) for t in grid])
        _require(bool(np.all(np.isfinite(mean))), "均值函数有非有限值")
        _require(abs(mean[0]) <= 1e-8 * max(1.0, mean[-1]), "m(0) 不为 0")
        _require(bool(np.all(np.diff(mean) >= -1e-9 * max(1.0, mean[-1]))), "均值函数出现下降")
        for t in np.linspace(0.1 * end, 1.2 * end, 8):
            h = 1e-4 * end
            slope = (fitted.mean_value(t + h) - fitted.mean_value(t - h)) / (2 * h)
            rate = fitted.intensity(float(t))
            _require(rate >= 0, "强度为负")
            _require(abs(slope - rate) <= 1e-3 * max(abs(rate), 1e-12), "强度不等于均值函数的导数")

    def distribution() -> None:
        if not fitted.provides_predictive:
            raise _Skipped("未提供预测分布")
        scale = float(np.median(half.intervals))
        grid = np.linspace(0.0, 8 * scale, 2001)
        cdf = np.array([fitted.predictive_cdf(half, float(x)) for x in grid])
        _require(
            bool(np.all(np.isfinite(cdf)) and np.all(cdf >= 0) and np.all(cdf <= 1)),
            "CDF 不在 [0, 1] 内",
        )
        _require(bool(np.all(np.diff(cdf) >= -1e-12)), "CDF 不是单调不减")
        inner = grid[1:]
        pdf = np.exp([fitted.predictive_logpdf(half, float(x)) for x in inner])
        area = float(np.sum((pdf[1:] + pdf[:-1]) / 2 * np.diff(inner)))
        _require(abs(area - (cdf[-1] - cdf[1])) <= 1e-3, "密度的积分与 CDF 不一致")

    run("unfitted", "未拟合时不给预测", unfitted)
    run("explicit_failure", "退化数据上显式失败", explicit_failure)
    run("deterministic", "同一种子结果可复现", deterministic)
    run("no_lookahead", "预测只用给定历史，不改动状态与数据", no_lookahead)
    run("finite", "OK 的预测是有限值", finite_forecasts)
    run("mean", "均值函数与强度一致", mean_function)
    run("distribution", "预测分布自洽", distribution)
    return AdmissionReport(name, tuple(checks))
