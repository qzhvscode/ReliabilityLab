"""Prediction metrics from textbook equations 6.1–6.5, pp. 98–99."""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class MetricSet:
    """Metrics and explicit counts for unavailable observations."""

    mae: float | None
    ae: float | None
    mspe: float | None
    rmse: float | None
    r2: float | None
    n_total: int
    n_used: int
    n_missing_pred: int
    n_ae_undefined: int


def compute_metrics(actual: Sequence[float], predicted: Sequence[float | None]) -> MetricSet:
    """Compute textbook equations 6.1–6.5 (pp. 98–99).

    MAE: equation 6.1; AE: equation 6.2; MSPE: equation 6.3;
    RMSE: equation 6.4; R²: equation 6.5.
    Equation 6.3 MSPE is sqrt(sum(relative error squared))/n, not RMSPE;
    n counts usable pairs whose actual value is nonzero.
    AE is stored as a fraction. Missing predictions and zero denominators are counted.
    Unequal lengths or nonfinite inputs raise ValueError rather than being discarded.
    """
    if len(actual) != len(predicted):
        raise ValueError("actual and predicted lengths must match")
    a = np.asarray(actual, dtype=float)
    if a.ndim != 1 or not np.all(np.isfinite(a)):
        raise ValueError("actual must be finite and one-dimensional")
    pairs = [(float(y), float(p)) for y, p in zip(a, predicted, strict=True) if p is not None]
    if any(not math.isfinite(p) for _, p in pairs):
        raise ValueError("predictions must be finite or None")
    n = len(pairs)
    missing = len(a) - n
    zeros = sum(y == 0 for y, _ in pairs)
    if not n:
        return MetricSet(None, None, None, None, None, len(a), 0, missing, 0)
    y = np.array([x for x, _ in pairs])
    pred = np.array([x for _, x in pairs])
    diff = y - pred
    relative = diff[y != 0] / y[y != 0]
    ae = float(np.mean(np.abs(relative))) if relative.size else None
    mspe = float(np.linalg.norm(relative) / len(relative)) if relative.size else None
    sse = float(np.sum(diff**2))
    sst = float(np.sum((y - np.mean(y)) ** 2))
    return MetricSet(
        float(np.mean(np.abs(diff))),
        ae,
        mspe,
        float(np.sqrt(sse / n)),
        1 - sse / sst if n >= 2 and sst > 0 else None,
        len(a),
        n,
        missing,
        zeros,
    )
