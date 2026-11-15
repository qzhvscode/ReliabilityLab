"""Likelihood surfaces and profile-likelihood intervals for GO and JM.

The GO likelihood has a ridge in (a, b): for every ``b`` the conditional MLE of
``a`` is available in closed form, ``â(b) = n / (1 − e^{−bT})``. JM has the same
weak identifiability in ``N₀``. Wald intervals (``θ̂ ± 1.96·se``) are symmetric and
hide this; profile intervals are not, and sometimes have no upper limit at all.

A missing limit is reported as ``None`` with a reason. The search boundary is
**never** returned as if it were an estimate.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from scipy.optimize import brentq, minimize_scalar
from scipy.stats import chi2

from reliabilitylab.data.contracts import EventData
from reliabilitylab.models.base import FitResult, FitStatus
from reliabilitylab.models.go import GO
from reliabilitylab.models.jm import JM
from reliabilitylab.solvers import default_fit_config

THRESHOLD = float(chi2.ppf(0.95, 1) / 2)  # 1.920729…
CONTOURS = (-3.0, -THRESHOLD, -0.5)
"""Δ log-likelihood levels: one-parameter 95%, 2-D 95% joint region, and a wider shell."""


@dataclass(frozen=True)
class Curve:
    """Profile curve: parameter values and log likelihood."""

    parameter: str
    values: tuple[float, ...]
    loglik: tuple[float, ...]


@dataclass(frozen=True)
class Interval:
    """Profile interval; ``None`` means the limit does not exist.

    The log-likelihood at each endpoint is kept so callers (and tests) can check
    that the endpoint really sits on the threshold.
    """

    lower: float | None
    upper: float | None
    note: str = ""
    lower_loglik: float | None = None
    upper_loglik: float | None = None


@dataclass(frozen=True)
class Profile:
    """Profile likelihood for one parameter, with the Wald comparison."""

    model: str
    parameter: str
    mle: float | None
    loglik_max: float
    threshold: float
    curve: Curve
    interval: Interval
    wald_lower: float | None
    wald_upper: float | None
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Surface:
    """GO two-dimensional log-likelihood surface around the MLE."""

    a_values: tuple[float, ...]
    b_values: tuple[float, ...]
    delta: tuple[tuple[float, ...], ...]
    ridge: tuple[tuple[float, float], ...]
    mle: tuple[float, float] | None
    note: str = ""


def _event_data(data: EventData, n: int | None) -> EventData:
    if n is None or n == data.n:
        return data
    from dataclasses import replace

    from reliabilitylab.data.contracts import from_intervals

    if not 1 <= n < data.n:
        raise ValueError("n must leave at least one observation")
    return from_intervals(
        data.intervals[:n],
        unit=data.unit,
        meta=replace(data.meta, censored=False),
    )


def _crossing(
    evaluate: Callable[[float], float],
    start: float,
    limit: float,
    target: float,
    *,
    upper: bool,
) -> float | None:
    """Root of ``evaluate(x) − target`` walking away from ``start`` towards ``limit``."""
    step = 1.15
    previous = start
    value_previous = evaluate(previous) - target
    for _ in range(400):
        current = previous * step if upper else previous / step
        if upper and current > limit:
            current = limit
        if not upper and current < limit:
            current = limit
        value = evaluate(current) - target
        if value_previous > 0 >= value:
            return float(brentq(lambda x: evaluate(x) - target, previous, current, xtol=1e-12))
        if current == limit:
            return None
        previous, value_previous = current, value
    return None


def _go_profiles(data: EventData) -> tuple[Profile, Profile, Surface, FitResult]:
    model = GO()
    fit = model.fit(data, default_fit_config())
    problem = model.estimation_problem(data)
    nll = problem.neg_log_lik
    n = data.n
    total = float(data.end_time)

    def a_hat(b: float) -> float:
        return n / (-math.expm1(-b * total))

    def ell_b(b: float) -> float:
        return -float(nll(np.array([a_hat(b), b])))

    def ell_any(a: float, b: float) -> float:
        return -float(nll(np.array([a, b])))

    ok = fit.status is FitStatus.OK and bool(fit.params)
    log_lo = math.log(1e-9 / total)
    log_hi = math.log(10.0 / total)
    boundary: str | None = None
    if ok:
        b_anchor = float(fit.params["b"])
        a_anchor = float(fit.params["a"])
        loglik_max = float(fit.log_lik)
    else:
        # The profile does not need the two-dimensional optimiser: with ``a``
        # eliminated in closed form, ℓ_p(b) is smooth in one dimension. Locating
        # its maximum here keeps the curve and the interval well defined instead
        # of returning 121 NaN points when the fitter gives up.
        search = minimize_scalar(
            lambda log_b: -ell_b(math.exp(log_b)),
            bounds=(log_lo, log_hi),
            method="bounded",
            options={"xatol": 1e-12},
        )
        span = log_hi - log_lo
        if float(search.x) - log_lo <= 0.01 * span:
            boundary = "lower"
        elif log_hi - float(search.x) <= 0.01 * span:
            boundary = "upper"
        b_anchor = math.exp(float(search.x))
        a_anchor = a_hat(b_anchor)
        loglik_max = -float(search.fun)

    # A supremum on the boundary is not a point estimate: b→0 with a→∞ keeps a·b
    # at the constant empirical rate, i.e. GO degenerates to a homogeneous Poisson
    # process. Reporting the search edge as ``mle`` would invent an estimate.
    b_mle = None if boundary else b_anchor
    a_mle = None if boundary else a_anchor

    if boundary:
        b_values = tuple(np.geomspace(1e-6 / total, 10.0 / total, 121))
        a_values = tuple(np.geomspace(max(0.01 * n, 1e-6), 1e3 * n, 121))
    else:
        b_values = tuple(np.geomspace(max(b_anchor / 8, 1e-9 / total), b_anchor * 8, 121))
        a_values = tuple(np.geomspace(max(a_anchor / 8, 1e-6), a_anchor * 8, 121))
    b_curve = Curve("b", b_values, tuple(ell_b(b) for b in b_values))

    def profile_a(a: float) -> float:
        result = minimize_scalar(
            lambda log_b: -ell_any(a, math.exp(log_b)),
            bounds=(math.log(1e-8 / total), math.log(50 / total)),
            method="bounded",
            options={"xatol": 1e-10},
        )
        return -float(result.fun)

    a_curve = Curve("a", a_values, tuple(profile_a(a) for a in a_values))

    target = loglik_max - THRESHOLD
    if boundary == "lower":
        # The profile falls away as b grows, so only the upper limit exists;
        # the lower side is the boundary itself, not a root.
        b_lower = 0.0
        # Walking *up* from the boundary anchor, so the limit is the upper end.
        b_upper = _crossing(ell_b, b_anchor, 1e3 / total, target, upper=True)
        a_lower = _crossing(profile_a, a_anchor, 1e-9, target, upper=False)
        a_upper = None
    elif boundary == "upper":
        b_lower = _crossing(ell_b, b_anchor, 1e-9 / total, target, upper=False)
        b_upper = None
        a_lower = None
        a_upper = _crossing(profile_a, a_anchor, 1e7, target, upper=True)
    else:
        b_lower = _crossing(ell_b, b_anchor, 1e-9 / total, target, upper=False)
        b_upper = _crossing(ell_b, b_anchor, 1e3 / total, target, upper=True)
        a_lower = _crossing(profile_a, a_anchor, 1e-9, target, upper=False)
        a_upper = _crossing(profile_a, a_anchor, 1e7, target, upper=True)

    def wald(name: str) -> tuple[float | None, float | None]:
        if not ok or not fit.std_err or name not in fit.std_err:
            return None, None
        value = float(fit.params[name])
        half = 1.96 * float(fit.std_err[name])
        return value - half, value + half

    notes = []
    if boundary == "lower":
        notes.append("似然上确界在 b→0、a→∞ 的边界上，GO 退化为齐次泊松过程，参数不可辨识")
    elif boundary == "upper":
        notes.append("似然上确界在 b 的搜索上界，参数不可辨识")
    elif not ok:
        notes.append(f"拟合状态 {fit.status.value}：MLE 与区间由剖面对 b 的一维有界搜索得到")

    if boundary == "lower":
        b_note = "下限为边界 b→0（GO 退化为齐次泊松过程，参数不可辨识）"
        if b_upper is None:
            b_note += "；上限不存在：剖面在上界仍高于阈值"
    elif boundary == "upper":
        b_note = "上限为搜索上界，参数不可辨识"
    else:
        b_note = "" if b_upper is not None else "上限不存在：剖面在搜索上限仍高于阈值"

    b_profile = Profile(
        "GO",
        "b",
        b_mle,
        loglik_max,
        THRESHOLD,
        b_curve,
        Interval(
            b_lower,
            b_upper,
            b_note,
            ell_b(b_lower) if b_lower else None,
            ell_b(b_upper) if b_upper is not None else None,
        ),
        *wald("b"),
        tuple(notes),
    )
    a_profile = Profile(
        "GO",
        "a",
        a_mle,
        loglik_max,
        THRESHOLD,
        a_curve,
        Interval(
            a_lower,
            a_upper,
            "" if a_upper is not None else "上限不存在：似然山脊沿 a 方向抬升",
            profile_a(a_lower) if a_lower is not None else None,
            profile_a(a_upper) if a_upper is not None else None,
        ),
        *wald("a"),
        tuple(notes),
    )

    if boundary:
        surface = Surface((), (), (), (), None, "似然上确界在边界上，二维曲面没有意义")
    else:
        surface = _go_surface(a_anchor, b_anchor, ell_any, total, n)
    return a_profile, b_profile, surface, fit


def _go_surface(
    a_mle: float | None,
    b_mle: float | None,
    ell_any: Callable[[float, float], float],
    total: float,
    n: int,
) -> Surface:
    if a_mle is None or b_mle is None or not math.isfinite(a_mle) or not math.isfinite(b_mle):
        return Surface((), (), (), (), None)
    a_values = np.geomspace(a_mle / 4, a_mle * 8, 61)
    b_values = np.geomspace(b_mle / 8, b_mle * 4, 61)
    peak = ell_any(a_mle, b_mle)
    delta = [[ell_any(float(a), float(b)) - peak for a in a_values] for b in b_values]
    ridge = tuple((float(b), n / (-math.expm1(-float(b) * total))) for b in b_values)
    return Surface(
        tuple(float(v) for v in a_values),
        tuple(float(v) for v in b_values),
        tuple(tuple(float(v) for v in row) for row in delta),
        ridge,
        (a_mle, b_mle),
    )


def _jm_profile(data: EventData) -> Profile:
    if not isinstance(data, EventData):
        raise ValueError("JM requires event data")
    model = JM()
    fit = model.fit(data, default_fit_config())
    problem = model.estimation_problem(data)
    nll = problem.neg_log_lik
    n = data.n
    tail = data.end_time - float(data.times[-1])
    total = float(np.sum(data.intervals) + tail)
    weighted = float(np.dot(np.arange(n, dtype=float), data.intervals) + n * tail)
    lower_boundary = float(n if tail > 0 else n - 1)

    def ell(n0: float) -> float:
        denominator = n0 * total - weighted
        if denominator <= 0:
            return -math.inf
        phi = n / denominator
        return -float(nll(np.array([n0, phi])))

    notes = []
    ok = fit.status is FitStatus.OK and fit.params
    if ok:
        n0_mle = float(fit.params["N0"])
        loglik_max = float(fit.log_lik)
        values = tuple(np.linspace(max(lower_boundary + 1e-6, n0_mle / 4), n0_mle * 6, 200))
        curve = Curve("N0", values, tuple(ell(v) for v in values))
        target = loglik_max - THRESHOLD
        lower = _crossing(ell, n0_mle, lower_boundary + 1e-9, target, upper=False)
        upper = _crossing(ell, n0_mle, n * 1e7, target, upper=True)
        interval = Interval(
            lower,
            upper,
            "" if upper is not None else "上限不存在：似然山脊，N₀ 越大剖面越平",
            ell(lower) if lower is not None else None,
            ell(upper) if upper is not None else None,
        )
        wald = (
            (n0_mle - 1.96 * fit.std_err["N0"], n0_mle + 1.96 * fit.std_err["N0"])
            if fit.std_err
            else (None, None)
        )
        return Profile("JM", "N0", n0_mle, loglik_max, THRESHOLD, curve, interval, *wald, ())

    # No finite interior MLE: W/S ≤ (n−1)/2, the profile keeps rising with N₀.
    if weighted / total <= (n - 1) / 2:
        notes.append("W/S ≤ (n−1)/2：JM 的似然在 N₀→∞ 上单调上升，没有有限内点极大值")
        interval_note = "上限不存在：没有有限内点极大值，剖面在 N₀→∞ 上单调上升"
    else:
        notes.append(f"拟合状态 {fit.status.value}：只画剖面，不形成区间")
        interval_note = f"不形成区间：拟合状态 {fit.status.value}"
    cap = n * 1e6
    values = tuple(np.geomspace(lower_boundary + 1e-3, cap, 200))
    loglik = tuple(ell(v) for v in values)
    best = int(np.nanargmax(loglik))
    return Profile(
        "JM",
        "N0",
        None,
        float(loglik[best]),
        THRESHOLD,
        Curve("N0", values, loglik),
        Interval(None, None, interval_note),
        None,
        None,
        tuple(notes),
    )


def go_profile(data: EventData, n: int | None = None) -> tuple[Profile, Profile, Surface]:
    """GO profiles for ``a`` and ``b`` plus the two-dimensional surface."""
    if not isinstance(data, EventData):
        raise ValueError("profile likelihood requires event intervals")
    sliced = _event_data(data, n)
    a_profile, b_profile, surface, _ = _go_profiles(sliced)
    return a_profile, b_profile, surface


def jm_profile(data: EventData, n: int | None = None) -> Profile:
    """JM profile for ``N₀`` with its Wald comparison."""
    if not isinstance(data, EventData):
        raise ValueError("JM profile likelihood requires event intervals")
    return _jm_profile(_event_data(data, n))
