"""Stationarity checks used before ARIMA modelling (textbook 6.2.1 step 1, p101)."""

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike


@dataclass(frozen=True)
class RunsTest:
    """Wald–Wolfowitz runs test about the median."""

    z: float
    runs: int
    n_above: int
    n_below: int

    @property
    def stationary(self) -> bool:
        """Two-sided 5% decision: |Z| < 1.96 is read as no evidence against randomness."""
        return abs(self.z) < 1.96


def runs_test(values: ArrayLike) -> RunsTest:
    """Runs test about the sample median (Wald & Wolfowitz, 1940).

    Values equal to the median carry no sign and are dropped. With n₁ values above and
    n₂ below the median and R runs:
    E[R] = 2n₁n₂/(n₁+n₂) + 1, Var[R] = 2n₁n₂(2n₁n₂ − n₁ − n₂) / ((n₁+n₂)²(n₁+n₂−1)),
    Z = (R − E[R]) / √Var[R]. The textbook uses this test to judge stationarity (p101).

    Raises:
        ValueError: if fewer than two values fall on each side of the median.
    """
    x = np.asarray(values, dtype=float)
    if x.ndim != 1 or not np.all(np.isfinite(x)):
        raise ValueError("values must be a finite one-dimensional sequence")
    signs = np.sign(x - np.median(x))
    signs = signs[signs != 0]
    n1 = int(np.sum(signs > 0))
    n2 = int(np.sum(signs < 0))
    if n1 < 2 or n2 < 2:
        raise ValueError("runs test needs at least two values on each side of the median")
    runs = 1 + int(np.sum(signs[1:] != signs[:-1]))
    n = n1 + n2
    expected = 2 * n1 * n2 / n + 1
    variance = 2 * n1 * n2 * (2 * n1 * n2 - n) / (n**2 * (n - 1))
    return RunsTest((runs - expected) / math.sqrt(variance), runs, n1, n2)


@dataclass(frozen=True)
class AdfTest:
    """Augmented Dickey–Fuller unit-root test result."""

    statistic: float
    p_value: float
    lags: int

    @property
    def stationary(self) -> bool:
        """Reject the unit root at the 5% level."""
        return self.p_value < 0.05


def adf_test(values: ArrayLike) -> AdfTest:
    """ADF test with a constant and AIC-selected lag (courseware P48, ``adfuller``).

    Raises:
        ValueError: for series too short for the test.
    """
    from statsmodels.tsa.stattools import adfuller

    x = np.asarray(values, dtype=float)
    if x.ndim != 1 or len(x) < 8 or not np.all(np.isfinite(x)):
        raise ValueError("ADF test needs at least 8 finite values")
    if np.ptp(x) == 0:
        raise ValueError("ADF test is undefined for a constant series")
    try:  # statsmodels ≥ 0.15 asks callers to choose the return type explicitly
        out = adfuller(x, autolag="AIC", result_object=False)
    except TypeError:  # statsmodels 0.14
        out = adfuller(x, autolag="AIC")
    stat, p_value, lags = out[0], out[1], out[2]
    return AdfTest(float(stat), float(p_value), int(lags))
