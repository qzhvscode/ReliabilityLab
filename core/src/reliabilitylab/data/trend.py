"""Laplace trend statistics and explicitly heuristic classifications."""

from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.stats import norm


def _series(values: ArrayLike, *, integers: bool = False) -> NDArray[np.float64]:
    x = np.asarray(values, dtype=float)
    if x.ndim != 1 or not x.size or not np.all(np.isfinite(x)) or np.any(x < 0):
        raise ValueError("Input must be a nonempty finite nonnegative sequence")
    if integers and np.any(x != np.floor(x)):
        raise ValueError("Grouped counts must be integers")
    return x


def laplace_intervals(intervals: ArrayLike) -> NDArray[np.float64]:
    """Rolling Kanoun–Laprie u(k), k=2..n; undefined zero-time prefixes are NaN."""
    x = _series(intervals)
    if len(x) < 2:
        raise ValueError("At least two intervals are required")
    t = np.cumsum(x)
    k = np.arange(2, len(x) + 1, dtype=float)
    total = t[1:]
    numerator = np.cumsum(t[:-1]) / (k - 1) - total / 2
    denom = total * np.sqrt(1 / (12 * (k - 1)))
    result = np.full(len(k), np.nan)
    np.divide(numerator, denom, out=result, where=denom > 0)
    return result


def laplace_grouped(counts: ArrayLike) -> NDArray[np.float64]:
    """Rolling grouped u(k), k=2..K; all-zero prefixes are undefined (NaN)."""
    x = _series(counts, integers=True)
    if len(x) < 2:
        raise ValueError("At least two groups are required")
    k = np.arange(2, len(x) + 1, dtype=float)
    totals = np.cumsum(x)[1:]
    weighted = np.cumsum(np.arange(len(x)) * x)[1:]
    denom = np.sqrt((k * k - 1) * totals / 12)
    result = np.full(len(k), np.nan)
    np.divide(weighted - (k - 1) * totals / 2, denom, out=result, where=denom > 0)
    return result


def arithmetic_mean(intervals: ArrayLike) -> NDArray[np.float64]:
    """Return running means of raw intervals including any zero observations."""
    x = _series(intervals)
    return np.cumsum(x) / np.arange(1, len(x) + 1)


class TrendKind(StrEnum):
    """Heuristic labels, including explicit insufficient-evidence state."""

    GROWTH = "GROWTH"
    S_SHAPED = "S_SHAPED"
    DECAY = "DECAY"
    STABLE = "STABLE"
    INSUFFICIENT = "INSUFFICIENT"


@dataclass(frozen=True)
class TrendVerdict:
    """Heuristic verdict, reasons, model families and threshold."""

    category: TrendKind
    reasons: tuple[str, ...]
    recommended_families: tuple[str, ...]
    threshold: float


def classify_trend(
    u_series: ArrayLike,
    alpha: float = 0.05,
    *,
    early_fraction: float = 0.5,
    tail_fraction: float = 0.25,
    threshold: float | None = None,
) -> TrendVerdict:
    """Heuristic on final u and trajectory, not a formal multiple-testing result.

    Two-sided normal threshold defaults to z(1-alpha/2). Early fraction is the
    first half; tail fraction is last quarter (at least two defined observations).
    S-shaped takes precedence for an earlier significant positive peak followed
    by a significantly negative final u. This conservative threshold reduces false
    S-shaped classifications but can miss weak S-shaped patterns. Growth requires
    a significant negative final u and a
    tail mean lower than the early mean. NaNs denote undefined prefixes only;
    an undefined final statistic is insufficient rather than stable.
    """
    u = np.asarray(u_series, dtype=float)
    if (
        u.ndim != 1
        or not 0 < alpha < 1
        or not 0 < early_fraction <= 1
        or not 0 < tail_fraction <= 1
    ):
        raise ValueError("Invalid series or classification parameters")
    if threshold is not None and (not np.isfinite(threshold) or threshold <= 0):
        raise ValueError("threshold must be finite and positive")
    z = float(norm.ppf(1 - alpha / 2) if threshold is None else threshold)
    if len(u) < 2 or not np.isfinite(u[-1]) or np.count_nonzero(np.isfinite(u)) < 2:
        return TrendVerdict(TrendKind.INSUFFICIENT, ("不足以判断趋势",), (), z)
    v = u[np.isfinite(u)]
    early = v[: max(1, int(np.ceil(len(v) * early_fraction)))]
    tail = v[-max(2, int(np.ceil(len(v) * tail_fraction))) :]
    final = float(v[-1])
    if np.max(early) > z and final < -z:
        return TrendVerdict(TrendKind.S_SHAPED, ("前段显著正峰，末值显著为负",), ("ISS",), z)
    if final < -z and np.mean(tail) < np.mean(early):
        return TrendVerdict(
            TrendKind.GROWTH, ("末值显著为负且后段均值低于前段",), ("GO", "MO", "JM"), z
        )
    if final > z:
        return TrendVerdict(TrendKind.DECAY, ("末值显著为正，可能不处于增长阶段",), (), z)
    return TrendVerdict(
        TrendKind.STABLE, ("未满足显著增长、退化或 S 型规则",), ("HPP", "时间序列"), z
    )
