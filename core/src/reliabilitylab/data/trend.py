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
    peak_u: float | None = None
    peak_k: int | None = None
    segment_u: float | None = None


def classify_trend(
    u_series: ArrayLike,
    observations: ArrayLike,
    alpha: float = 0.05,
    *,
    grouped: bool = False,
    k_min: int = 10,
    seg_min: int = 10,
) -> TrendVerdict:
    """Classify a rolling u curve using a separate post-peak Laplace test.

    This is a heuristic, not a calibrated multiple-testing guarantee. ``u_series``
    corresponds to k=2..n and ``observations`` are the n original intervals or
    group counts. The two-sided threshold is z(1-alpha/2). Search for the maximum
    finite u only at k >= k_min (default 10); a significant peak followed by at
    least seg_min (default 10) observations is S-shaped only if the Laplace
    statistic of those subsequent observations is below -z. Otherwise the final
    full-series u determines growth, decay or stable. Undefined final u is
    insufficient evidence. Values in the series are never removed or renumbered.
    """
    u = np.asarray(u_series, dtype=float)
    x = _series(observations, integers=grouped)
    if u.ndim != 1 or len(u) != max(0, len(x) - 1) or np.any(np.isinf(u)):
        raise ValueError("u_series must contain one value for each k=2..n")
    if not 0 < alpha < 1 or not isinstance(k_min, int) or k_min < 2:
        raise ValueError("alpha must be in (0,1) and k_min >= 2")
    if not isinstance(seg_min, int) or seg_min < 2:
        raise ValueError("seg_min must be at least 2")
    z = float(norm.ppf(1 - alpha / 2))
    if not len(u) or not np.isfinite(u[-1]):
        return TrendVerdict(TrendKind.INSUFFICIENT, ("末值未定义，无法判断趋势",), (), z)
    positions = np.arange(2, len(x) + 1)
    eligible = np.flatnonzero((positions >= k_min) & np.isfinite(u))
    peak_u = None
    peak_k = None
    segment_u = None
    if len(eligible):
        peak_idx = int(eligible[np.argmax(u[eligible])])
        peak_u = float(u[peak_idx])
        peak_k = int(positions[peak_idx])
        after = x[peak_k:]
        if peak_u > z and len(after) >= seg_min:
            segment = laplace_grouped(after) if grouped else laplace_intervals(after)
            if np.isfinite(segment[-1]):
                segment_u = float(segment[-1])
                if segment_u < -z:
                    reason = (
                        f"k={peak_k} 峰值 {peak_u:.4f} > {z:.4f}；"
                        f"峰后 {len(after)} 个观测单独检验 u={segment_u:.4f} < -{z:.4f}"
                    )
                    return TrendVerdict(
                        TrendKind.S_SHAPED, (reason,), ("ISS",), z, peak_u, peak_k, segment_u
                    )
    final = float(u[-1])
    if final < -z:
        category, families, reason = (
            TrendKind.GROWTH,
            ("GO", "MO", "JM"),
            f"末值 {final:.4f} < -{z:.4f}",
        )
    elif final > z:
        category, families, reason = TrendKind.DECAY, (), f"末值 {final:.4f} > {z:.4f}"
    else:
        category, families, reason = (
            TrendKind.STABLE,
            ("HPP", "时间序列"),
            f"末值 {final:.4f} 在 ±{z:.4f} 范围内",
        )
    return TrendVerdict(category, (reason,), families, z, peak_u, peak_k, segment_u)
