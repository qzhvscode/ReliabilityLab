"""H3 prequential diagnostics: u-plot, y-plot and sequential likelihood ratio.

Abdel-Ghaly, Chan & Littlewood (1986) judge the *predictive distribution*, not the
point forecast. The shared quantity is ``u_i = F_i(x_i)``: the one-step
distribution of the next interval evaluated at the observed value.

* ``u_plot`` — empirical CDF of ``u`` against the diagonal. The KS distance is D;
  the **sign at the point of maximum deviation**, ``d = F_n(u) − u``, names the
  direction: ``d > 0`` means the observed intervals are generally shorter than
  predicted (**偏乐观**), ``d < 0`` the opposite (**偏悲观**).
* ``y_plot`` — with ``x_i = −ln(1 − u_i)`` and cumulative shares
  ``y_i = Σ_{j≤i} x_j / Σ_{j≤m} x_j``, the y-plot should be uniform. ``u_i = 1``
  makes ``x_i`` infinite, so that point is dropped and counted, never clipped.
* ``plr`` — cumulative ``Σ [ln f_A(x_j) − ln f_B(x_j)]``; the final value > 0 means
  A's predictive distribution is better. The value and direction are reported;
  no significance test is attached.

``prequential_table`` sums the predictive log densities on the **common steps**
only — every step where all models that have a predictive distribution recorded
one. Summing each model over its own steps would compare different numbers of
terms and make the column meaningless. Models without a predictive distribution
(GM11, BP, SVR) get ``log_likelihood = None``, not 0.

GO and ISS have defective predictive distributions (mass escapes to infinity), so
``u`` never exceeds ``F(∞)``; the values are used as they are. ARIMA's predictive
distribution is a normal approximation. GM11, BP and SVR have none.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from scipy.stats import kstest

ALPHA = 0.05


@dataclass(frozen=True)
class UPlot:
    """KS distance and the direction read off the two one-sided distances.

    ``d_plus = max(F_n(u) − u)`` and ``d_minus = max(u − F_n(u))``; the larger side
    names the direction and the KS distance is their maximum. ``deviation`` keeps
    the signed value of that larger side.
    """

    n: int
    d: float
    p_value: float
    direction: str
    deviation: float
    d_plus: float
    d_minus: float
    excluded: int = 0


@dataclass(frozen=True)
class YPlot:
    """Cumulative-share transform read against the uniform distribution."""

    n: int
    d: float
    p_value: float
    points: tuple[tuple[int, float], ...]
    excluded: int = 0


@dataclass(frozen=True)
class PLR:
    """Cumulative log density ratio between two models."""

    first: str
    second: str
    steps: tuple[int, ...]
    cumulative: tuple[float, ...]
    final: float
    direction: str


@dataclass(frozen=True)
class ModelQuality:
    """One row of :func:`prequential_table`.

    ``log_likelihood`` is summed over ``log_lik_steps`` common steps and is ``None``
    when the model provides no predictive distribution.
    """

    model: str
    n: int
    log_likelihood: float | None
    log_lik_steps: int
    u_d: float | None
    u_direction: str | None
    y_d: float | None


def _clean(values: Sequence[float]) -> tuple[np.ndarray, int]:
    array = np.asarray([value for value in values], dtype=float)
    finite = np.isfinite(array) & (array >= 0) & (array <= 1)
    excluded = int(np.size(array) - np.count_nonzero(finite))
    return array[finite], excluded


def u_plot(us: Sequence[float]) -> UPlot:
    """Empirical CDF of ``u``; direction from the sign at maximum deviation."""
    values, excluded = _clean(us)
    if len(values) < 3:
        raise ValueError("u-plot needs at least three usable points")
    ordered = np.sort(values)
    n = len(ordered)
    empirical = np.arange(1, n + 1) / n
    deviation = empirical - ordered
    d_plus = float(np.max(deviation))
    d_minus = float(-np.min(deviation))
    if d_plus > d_minus:
        direction, signed = "偏乐观", d_plus
    elif d_minus > d_plus:
        direction, signed = "偏悲观", -d_minus
    else:
        direction, signed = "无明显偏差", 0.0
    ks = kstest(ordered, "uniform")
    return UPlot(
        n,
        float(ks.statistic),
        float(ks.pvalue),
        direction,
        signed,
        d_plus,
        d_minus,
        excluded,
    )


def y_plot(us: Sequence[float]) -> YPlot:
    """Transform ``u`` to cumulative exponential shares and read them as uniform."""
    values, excluded = _clean(us)
    if len(values) < 3:
        raise ValueError("y-plot needs at least three usable points")
    # u = 1 gives an infinite x, so it is dropped and counted, never clipped.
    infinite = int(np.count_nonzero(values >= 1.0))
    finite = values[values < 1.0]
    excluded += infinite
    if len(finite) < 3:
        raise ValueError("y-plot needs at least three points with u < 1")
    x = -np.log1p(-finite)
    total = float(np.sum(x))
    if total <= 0:
        raise ValueError("all transformed values are zero")
    shares = np.cumsum(x)[:-1] / total
    points = tuple((index + 1, float(value)) for index, value in enumerate(shares))
    ks = kstest(shares, "uniform")
    return YPlot(len(shares), float(ks.statistic), float(ks.pvalue), points, excluded)


def plr(
    first: Sequence[float],
    second: Sequence[float],
    steps: Sequence[int] | None = None,
    names: tuple[str, str] = ("A", "B"),
) -> PLR:
    """Cumulative log density ratio on the steps where both densities exist."""
    one = np.asarray(first, dtype=float)
    two = np.asarray(second, dtype=float)
    if one.shape != two.shape:
        raise ValueError("both models must supply the same number of steps")
    usable = np.isfinite(one) & np.isfinite(two)
    if np.count_nonzero(usable) < 3:
        raise ValueError("PLR needs at least three common steps")
    cumulative = np.cumsum(one[usable] - two[usable])
    order = np.flatnonzero(usable)
    step_values = tuple(int(steps[index]) if steps is not None else index + 1 for index in order)
    final = float(cumulative[-1])
    direction = f"{names[0]} 更好" if final > 0 else f"{names[1]} 更好" if final < 0 else "无差别"
    return PLR(
        names[0], names[1], step_values, tuple(float(v) for v in cumulative), final, direction
    )


def prequential_table(
    results: Mapping[str, object],
) -> tuple[list[ModelQuality], dict[tuple[str, str], float]]:
    """Per-model quality and the pairwise final-PLR matrix.

    ``results`` maps model names to ``RollingResult`` objects that were produced
    with ``record_prequential=True`` (``u`` and ``logpdf`` filled in).
    """
    rows = []
    logs: dict[str, dict[int, float]] = {}
    for name, result in results.items():
        logs[name] = {
            point.index: point.logpdf
            for point in result.points
            if getattr(point, "logpdf", None) is not None
        }

    names = list(results)
    # The column is only comparable if every sum covers the same steps.
    predictive = [name for name in names if logs[name]]
    common_steps = (
        sorted(set.intersection(*(set(logs[name]) for name in predictive))) if predictive else []
    )

    for name, result in results.items():
        points = [point for point in result.points if getattr(point, "u", None) is not None]
        us = [point.u for point in points]
        if logs[name] and common_steps:
            total = float(sum(logs[name][step] for step in common_steps))
            steps = len(common_steps)
        else:
            total, steps = None, 0
        try:
            u_result = u_plot(us)
            u_d, direction = u_result.d, u_result.direction
        except ValueError:
            u_d, direction = None, None
        try:
            y_result = y_plot(us)
            y_d = y_result.d
        except ValueError:
            y_d = None
        rows.append(ModelQuality(name, len(us), total, steps, u_d, direction, y_d))

    matrix: dict[tuple[str, str], float] = {}
    for left in names:
        for right in names:
            if left == right:
                continue
            common = sorted(set(logs[left]) & set(logs[right]))
            if len(common) < 3:
                continue
            matrix[(left, right)] = float(
                sum(logs[left][step] - logs[right][step] for step in common)
            )
    return rows, matrix
