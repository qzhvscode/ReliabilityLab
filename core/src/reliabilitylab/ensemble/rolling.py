"""Textbook 6.4.1 ensemble forecasts built on H1 rolling results.

Weights at step *t* use only observations and errors from steps before *t*.
The textbook's "mean-square-error inverse" method is implemented literally as
``D**(-1/2)`` (equation 6.61), not as the reciprocal of the mean squared error.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from reliabilitylab.models.base import FitStatus, IntervalForecast, PredStatus
from reliabilitylab.validation.metrics import compute_metrics
from reliabilitylab.validation.rolling import RollingPoint, RollingResult

ENSEMBLE_METHODS = {
    "equal": "ENS-EQ",
    "mse": "ENS-MSE",
    "var": "ENS-VAR",
    "plr": "ENS-PLR",
}


def _aligned(
    results: Mapping[str, RollingResult],
) -> tuple[dict[str, dict[int, RollingPoint]], tuple[int, ...]]:
    """Validate identical windows and observations; return per-model point maps."""
    maps = {
        name: {point.index: point for point in result.points} for name, result in results.items()
    }
    windows = {tuple(sorted(points)) for points in maps.values()}
    if len(windows) != 1:
        raise ValueError("ensemble members have different evaluation windows")
    indices = tuple(next(iter(windows)))
    for index in indices:
        if len({points[index].actual for points in maps.values()}) != 1:
            raise ValueError("ensemble members have different observations at a shared index")
    return maps, indices


def _is_valid(point: RollingPoint | None) -> bool:
    return bool(
        point is not None
        and point.forecast.status is PredStatus.OK
        and point.forecast.point is not None
        and math.isfinite(point.forecast.point)
    )


def _equal(members: Sequence[str]) -> dict[str, float]:
    if not members:
        return {}
    weight = 1.0 / len(members)
    return {member: weight for member in members}


def _normalise(scores: Mapping[str, float]) -> dict[str, float]:
    """Log-sum-exp normalisation; avoids underflow for long likelihood products."""
    if not scores:
        return {}
    top = max(scores.values())
    weights = {name: math.exp(value - top) for name, value in scores.items()}
    total = sum(weights.values())
    return {name: value / total for name, value in weights.items()}


def _error_sums(
    maps: dict[str, dict[int, RollingPoint]],
    members: Sequence[str],
    prior: Sequence[int],
) -> dict[str, float]:
    sums = {}
    for member in members:
        total = 0.0
        count = 0
        for index in prior:
            point = maps[member][index]
            if _is_valid(point):
                total += (point.actual - point.forecast.point) ** 2
                count += 1
        if count:
            sums[member] = total
    return sums


def _static_weights(
    method: str,
    maps: dict[str, dict[int, RollingPoint]],
    indices: tuple[int, ...],
    index: int,
    valid: Sequence[str],
) -> dict[str, float]:
    prior = [item for item in indices if item < index]
    if not prior:
        return _equal(valid)
    sums = _error_sums(maps, valid, prior)
    if not sums:
        return _equal(valid)
    zeros = [name for name, value in sums.items() if value <= 0]
    if zeros:  # perfect prior predictions dominate; ties share equally
        return _equal(zeros)
    if method == "mse":
        scores = {name: -0.5 * math.log(value) for name, value in sums.items()}
    else:  # variance inverse, equation 6.62
        scores = {name: -math.log(value) for name, value in sums.items()}
    return _normalise(scores)


def _plr_weights(
    maps: dict[str, dict[int, RollingPoint]],
    indices: tuple[int, ...],
    index: int,
    valid: Sequence[str],
) -> dict[str, float]:
    """Sequential likelihood weights; every member already provides a log density."""
    prior = [item for item in indices if item < index]
    if not prior:
        return _equal(valid)
    scores: dict[str, float] = {}
    for member in valid:
        logs = [maps[member][item].logpdf for item in prior]
        if any(value is None or not math.isfinite(value) for value in logs):
            continue
        scores[member] = float(sum(logs))
    if not scores:
        return _equal(valid)
    return _normalise(scores)


def combine_rolling(
    results: Mapping[str, RollingResult],
    method: str,
    members: Sequence[str] | None = None,
    warmup: int = 5,
) -> RollingResult:
    """Combine rolling forecasts with equal, MSE, variance or sequential-likelihood weights.

    Args:
        results: Single-model rolling results keyed by uppercase model name.
        method: ``equal``, ``mse``, ``var`` or ``plr``.
        members: Member names; defaults to every supplied result.
        warmup: Number of initial steps combined with equal weights.

    Raises:
        ValueError: for an unknown method, empty/unknown members, duplicate names,
            negative warmup, or results with different windows/observations.
    """
    if method not in ENSEMBLE_METHODS:
        raise ValueError(f"unknown ensemble method: {method}")
    if warmup < 0:
        raise ValueError("warmup must be nonnegative")
    maps, indices = _aligned(results)
    chosen = tuple(results) if members is None else tuple(members)
    if not chosen:
        raise ValueError("at least one ensemble member is required")
    if len(chosen) != len(set(chosen)):
        raise ValueError("ensemble members must be unique")
    unknown = [name for name in chosen if name not in maps]
    if unknown:
        raise ValueError(f"unknown ensemble members: {', '.join(unknown)}")
    capable = [
        name for name in chosen if any(point.logpdf is not None for point in results[name].points)
    ]
    excluded = [name for name in chosen if name not in capable]
    # PLR is a likelihood ratio: members without a predictive density cannot enter it at all,
    # not even during the equal-weight warmup.
    pool = tuple(capable) if method == "plr" else chosen
    if method == "plr" and not pool:
        raise ValueError("PLR requires at least one member with predictive logpdf")
    points = []
    partial_steps = 0
    for step, index in enumerate(indices):
        actual = float(maps[chosen[0]][index].actual)
        valid = [name for name in pool if _is_valid(maps[name][index])]
        weights: dict[str, float] = {}
        if not valid:
            forecast = IntervalForecast(
                index,
                None,
                None,
                PredStatus.FAILED,
                basis="ensemble",
                reason="no valid ensemble member",
            )
            partial_steps += 1
        else:
            if method == "equal" or step < warmup:
                weights = _equal(valid)
            elif method == "plr":
                weights = _plr_weights(maps, indices, index, valid)
            else:
                weights = _static_weights(method, maps, indices, index, valid)
            if len(valid) != len(pool) or len(valid) != len(weights):
                partial_steps += 1
            combined = sum(
                weight * maps[name][index].forecast.point for name, weight in weights.items()
            )
            if math.isfinite(combined):
                forecast = IntervalForecast(
                    index,
                    None,
                    None,
                    PredStatus.OK,
                    basis="ensemble",
                    point=float(combined),
                )
            else:
                weights = {}
                forecast = IntervalForecast(
                    index,
                    None,
                    None,
                    PredStatus.FAILED,
                    basis="ensemble",
                    reason="non-finite ensemble point",
                )
        points.append(
            RollingPoint(
                index - 1,
                actual,
                forecast,
                False,
                FitStatus.OK,
                None,
                weights=weights or None,
                members=tuple(weights),
            )
        )
    metrics = compute_metrics(
        [point.actual for point in points],
        [
            point.forecast.point if point.forecast.status is PredStatus.OK else None
            for point in points
        ],
    )
    tuning = {
        "ensemble": {
            "method": method,
            "display": ENSEMBLE_METHODS[method],
            "members": list(pool),
            "requested_members": list(chosen),
            "warmup": warmup,
            "plr_excluded": excluded,
            "n_steps_partial": partial_steps,
        }
    }
    return RollingResult(tuple(points), metrics, None, tuning)


def combine_all(
    results: Mapping[str, RollingResult],
    members: Sequence[str] | None = None,
    warmup: int = 5,
) -> dict[str, RollingResult]:
    """Return the textbook ensembles keyed by their display names.

    PLR is omitted when no supplied member provides a predictive log density, because the
    sequential likelihood ratio is undefined without one.
    """
    chosen = tuple(results) if members is None else tuple(members)
    has_density = any(
        any(point.logpdf is not None for point in results[name].points) for name in chosen
    )
    return {
        display: combine_rolling(results, method, members=members, warmup=warmup)
        for method, display in ENSEMBLE_METHODS.items()
        if method != "plr" or has_density
    }
