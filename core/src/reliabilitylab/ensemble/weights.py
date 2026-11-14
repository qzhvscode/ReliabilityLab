"""Textbook ensemble weight formulas (6.60–6.63), shared by rolling and audit.

The textbook's "mean-square-error inverse" method (equation 6.61) is implemented
literally as ``D**(-1/2)``, not as the reciprocal of the mean squared error. ``D``
here is the **mean** squared one-step error over the member's usable points, so a
member with fewer usable points is not rewarded for having a smaller total.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

ENSEMBLE_METHODS = {
    "equal": "ENS-EQ",
    "mse": "ENS-MSE",
    "var": "ENS-VAR",
    "plr": "ENS-PLR",
}


def equal_weights(members: Sequence[str]) -> dict[str, float]:
    """Equation 6.60: ``w_j = 1/J``."""
    if not members:
        return {}
    weight = 1.0 / len(members)
    return {member: weight for member in members}


def normalise(scores: Mapping[str, float]) -> dict[str, float]:
    """Normalise scores with log-sum-exp; avoids underflow for long likelihood products."""
    if not scores:
        return {}
    top = max(scores.values())
    weights = {name: math.exp(value - top) for name, value in scores.items()}
    total = sum(weights.values())
    return {name: value / total for name, value in weights.items()}


def static_weights(method: str, mean_squared: Mapping[str, float]) -> dict[str, float]:
    """Weights from mean squared one-step errors (equations 6.61 and 6.62).

    Args:
        method: ``mse`` for ``D**(-1/2)`` (6.61) or ``var`` for ``D**(-1)`` (6.62).
        mean_squared: Mean squared error per member over its usable points.

    Raises:
        ValueError: for an unknown method or a non-finite/negative error.
    """
    if method not in ("mse", "var"):
        raise ValueError(f"unknown static ensemble method: {method}")
    usable = {}
    for name, value in mean_squared.items():
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"invalid mean squared error for {name}: {value}")
        usable[name] = value
    if not usable:
        return {}
    zeros = [name for name, value in usable.items() if value <= 0]
    if zeros:  # perfect prior predictions dominate; ties share equally
        return equal_weights(zeros)
    if method == "mse":
        scores = {name: -0.5 * math.log(value) for name, value in usable.items()}
    else:
        scores = {name: -math.log(value) for name, value in usable.items()}
    return normalise(scores)


def plr_weights(log_likelihoods: Mapping[str, float]) -> dict[str, float]:
    """Equation 6.63 in log space: weights from cumulative log predictive densities."""
    return normalise(log_likelihoods)
