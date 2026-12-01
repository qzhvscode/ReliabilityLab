"""NHPP models written as a mean-value formula, e.g. ``a*(1-exp(-b*t))``.

The expression is parsed into a tree of whitelisted arithmetic nodes and evaluated by
this module only: there is no ``eval`` and no attribute, call or name lookup beyond the
list below. The intensity λ(t) = m'(t) comes from dual numbers, so it is exact rather
than a finite difference.
"""

from __future__ import annotations

import ast
import itertools
import math
import re
from collections.abc import Callable
from fractions import Fraction

import numpy as np
from scipy.optimize import brentq, minimize
from scipy.special import gammaln, xlogy

from reliabilitylab.data.contracts import EventData, GroupedData
from reliabilitylab.models.base import (
    EstimationProblem,
    FitConfig,
    FitResult,
    FitStatus,
    ModelCard,
)
from reliabilitylab.models.nhpp import NHPP

MAX_LENGTH = 200
MAX_NODES = 120
MAX_PARAMS = 4
MAX_RELATIVE_SE = 100.0
KEY_PATTERN = re.compile(r"[a-z][a-z0-9_]{1,15}")
NAME_PATTERN = re.compile(r"[a-zA-Z][a-zA-Z0-9_]{0,15}")

Dual = tuple[np.ndarray, np.ndarray]


class FormulaError(ValueError):
    """The expression is not an acceptable mean-value formula."""


def _exp(x: Dual) -> Dual:
    value = np.exp(x[0])
    return value, value * x[1]


def _expm1(x: Dual) -> Dual:
    return np.expm1(x[0]), np.exp(x[0]) * x[1]


def _log(x: Dual) -> Dual:
    return np.log(x[0]), x[1] / x[0]


def _log1p(x: Dual) -> Dual:
    return np.log1p(x[0]), x[1] / (1 + x[0])


def _sqrt(x: Dual) -> Dual:
    value = np.sqrt(x[0])
    return value, x[1] / (2 * value)


def _tanh(x: Dual) -> Dual:
    value = np.tanh(x[0])
    return value, (1 - value**2) * x[1]


FUNCTIONS = {
    "exp": _exp,
    "expm1": _expm1,
    "log": _log,
    "log1p": _log1p,
    "sqrt": _sqrt,
    "tanh": _tanh,
}


class Formula:
    """A parsed m(t) with positive parameters, in order of first appearance."""

    def __init__(self, expression: str) -> None:
        text = expression.strip()
        if not text or len(text) > MAX_LENGTH:
            raise FormulaError(f"公式不能为空，且不超过 {MAX_LENGTH} 个字符")
        try:
            body = ast.parse(text.replace("^", "**"), mode="eval").body
        except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
            raise FormulaError("公式语法错误") from exc
        if sum(1 for _ in ast.walk(body)) > MAX_NODES:
            raise FormulaError("公式过于复杂")
        params: list[str] = []
        self._check(body, params)
        if "t" not in params:
            raise FormulaError("公式必须含有时间变量 t")
        self.params = tuple(name for name in params if name != "t")
        if not 1 <= len(self.params) <= MAX_PARAMS:
            raise FormulaError(f"参数个数须在 1–{MAX_PARAMS} 之间")
        self.expression = text
        self._body = body

    def _check(self, node: ast.AST, names: list[str]) -> None:
        if isinstance(node, ast.BinOp) and isinstance(
            node.op, ast.Add | ast.Sub | ast.Mult | ast.Div | ast.Pow
        ):
            self._check(node.left, names)
            self._check(node.right, names)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
            self._check(node.operand, names)
        elif isinstance(node, ast.Constant):
            if type(node.value) not in (int, float) or not abs(node.value) <= 1e12:
                raise FormulaError("常数必须是有限的实数")
        elif isinstance(node, ast.Name):
            if node.id in FUNCTIONS or not NAME_PATTERN.fullmatch(node.id):
                raise FormulaError(f"不能使用的名称：{node.id}")
            if node.id not in names:
                names.append(node.id)
        elif isinstance(node, ast.Call):
            if (
                not isinstance(node.func, ast.Name)
                or node.func.id not in FUNCTIONS
                or len(node.args) != 1
                or node.keywords
            ):
                raise FormulaError("只能使用单参数函数：" + "、".join(FUNCTIONS))
            self._check(node.args[0], names)
        else:
            raise FormulaError("公式只能包含数字、参数、t、四则运算、乘方和允许的函数")

    def equivalence_key(self) -> tuple:
        """Canonical signature under supported algebraic rewrites and parameter renaming."""
        return min(
            _formula_key(self._body, dict(zip(self.params, order, strict=True)))
            for order in itertools.permutations(range(len(self.params)))
        )

    def dual(self, t: np.ndarray | float, values: dict[str, float]) -> Dual:
        """Return m(t) and dm/dt; domain errors surface as NaN or infinities."""
        time = np.asarray(t, dtype=float)
        with np.errstate(all="ignore"):
            return self._eval(self._body, time, values)

    def _eval(self, node: ast.AST, t: np.ndarray, values: dict[str, float]) -> Dual:
        if isinstance(node, ast.Constant):
            return np.full_like(t, float(node.value)), np.zeros_like(t)
        if isinstance(node, ast.Name):
            if node.id == "t":
                return t, np.ones_like(t)
            return np.full_like(t, float(values[node.id])), np.zeros_like(t)
        if isinstance(node, ast.UnaryOp):
            value, slope = self._eval(node.operand, t, values)
            return (-value, -slope) if isinstance(node.op, ast.USub) else (value, slope)
        if isinstance(node, ast.Call):
            return FUNCTIONS[node.func.id](self._eval(node.args[0], t, values))
        u, du = self._eval(node.left, t, values)
        v, dv = self._eval(node.right, t, values)
        if isinstance(node.op, ast.Add):
            return u + v, du + dv
        if isinstance(node.op, ast.Sub):
            return u - v, du - dv
        if isinstance(node.op, ast.Mult):
            return u * v, du * v + u * dv
        if isinstance(node.op, ast.Div):
            return u / v, (du * v - u * dv) / v**2
        value = np.power(u, v)
        slope = np.where(du == 0, 0.0, v * np.power(u, v - 1) * du)
        slope = slope + np.where(dv == 0, 0.0, value * np.log(u) * dv)
        return value, slope


def _combine(operator: str, *terms: tuple) -> tuple:
    parts = tuple(
        sorted(part for term in terms for part in (term[1:] if term[0] == operator else (term,)))
    )
    return (operator, *parts)


def _negate(term: tuple) -> tuple:
    if term[0] == "number":
        return ("number", -term[1])
    if term[0] == "+":
        return _combine("+", *(_negate(part) for part in term[1:]))
    if term[0] == "neg":
        return term[1]
    return ("neg", term)


def _formula_key(node: ast.AST, names: dict[str, int]) -> tuple:
    """Conservative rewrites on a previously validated expression tree."""
    match node:
        case ast.Constant(value=value):
            return ("number", Fraction(str(value)))
        case ast.Name(id="t"):
            return ("time",)
        case ast.Name(id=name):
            return ("parameter", names[name])
        case ast.UnaryOp(op=op, operand=part):
            value = _formula_key(part, names)
            return _negate(value) if isinstance(op, ast.USub) else value
        case ast.Call(func=ast.Name(id=name), args=[part]):
            value = _formula_key(part, names)
            if name == "expm1":
                return _combine("+", ("exp", value), ("number", -1))
            return (name, value)
        case ast.BinOp(left=left, op=op, right=right):
            a, b = _formula_key(left, names), _formula_key(right, names)
            if isinstance(op, ast.Add):
                return _combine("+", a, b)
            if isinstance(op, ast.Sub):
                return _combine("+", a, _negate(b))
            if isinstance(op, ast.Div):
                if b[0] == "number" and b[1] != 0:
                    return _combine("*", a, ("number", Fraction(1) / b[1]))
                negated = _negate(a)
                if negated < a:
                    return _negate(("Div", negated, b))
            if isinstance(op, ast.Mult):
                negative = (a[0] == "neg") != (b[0] == "neg")
                product = _combine("*", a[1] if a[0] == "neg" else a, b[1] if b[0] == "neg" else b)
                return _negate(product) if negative else product
            if isinstance(op, ast.Pow) and a[0] == "*" and b in (("number", 2), ("number", 3)):
                return _combine("*", *(("Pow", term, b) for term in a[1:]))
            return (type(op).__name__, a, b)
    raise AssertionError("Validated formula contains an unsupported node")


def _newton(objective: Callable[[np.ndarray], float], z: np.ndarray) -> np.ndarray:
    """Newton steps on a central-difference Hessian; stops when a step does not help.

    The simplex gets close, but strongly correlated parameters leave it short of the
    gradient tolerance that the solver (rightly) insists on.
    """
    size = len(z)
    value = objective(z)
    step = np.eye(size) * 1e-4
    for _ in range(20):
        plus = [objective(z + step[i]) for i in range(size)]
        minus = [objective(z - step[i]) for i in range(size)]
        farther_plus = [objective(z + 2 * step[i]) for i in range(size)]
        farther_minus = [objective(z - 2 * step[i]) for i in range(size)]
        if not np.all(np.isfinite([plus, minus, farther_plus, farther_minus])):
            break
        near = np.subtract(plus, minus)
        far = np.subtract(farther_plus, farther_minus)
        # Five-point stencil: with ln T ≈ 11 the three-point bias alone exceeds 1e-4.
        grad = (8 * near - far) / 12e-4
        hess = np.empty((size, size))
        for i in range(size):
            for j in range(size):
                hess[i, j] = (
                    objective(z + step[i] + step[j])
                    - objective(z + step[i] - step[j])
                    - objective(z - step[i] + step[j])
                    + objective(z - step[i] - step[j])
                ) / 4e-8
        if not (np.all(np.isfinite(grad)) and np.all(np.isfinite(hess))):
            break
        if np.any(np.linalg.eigvalsh(hess) <= 0):
            break
        move = np.linalg.solve(hess, grad)
        candidate = z - move
        new = objective(candidate)
        if not new <= value + 1e-9:
            break
        z, value = candidate, new
        if np.max(np.abs(move)) < 1e-9:
            break
    return z


class FormulaNHPP(NHPP):
    """NHPP whose mean value function is a user formula; all parameters positive."""

    formula: Formula

    def estimation_problem(self, data: EventData | GroupedData) -> EstimationProblem:
        """Use event intensities or Poisson likelihood of observed bin increments."""
        formula = self.formula
        grouped = isinstance(data, GroupedData)
        if grouped:
            n = int(data.counts.sum())
            n_obs, end = len(data.counts), float(data.edges[-1])
            grid = np.append(data.edges, 0.0)
            normalizer = float(np.sum(gammaln(data.counts.astype(float) + 1)))
        else:
            n = n_obs = data.n
            end = float(data.end_time)
            grid = np.append(data.times, [0.0, end])
        if n <= 0 or n_obs <= len(formula.params) or end <= 0:
            raise ValueError("观测数须多于参数个数，且至少有一次失效")

        def nll(vector) -> float:
            values = dict(zip(formula.params, map(float, vector), strict=True))
            mean, slope = formula.dual(grid, values)
            if not np.all(np.isfinite(mean)):
                return math.inf
            if grouped:
                if abs(mean[-1]) > 1e-9 * max(1.0, abs(mean[-2])):
                    return math.inf
                mass = np.diff(mean[:-1])
                if (
                    np.any(mean[:-1] < 0)
                    or np.any(mass < 0)
                    or np.any((mass == 0) & (data.counts > 0))
                ):
                    return math.inf
                value = float(np.sum(mass - xlogy(data.counts, mass)) + normalizer)
            else:
                rate = slope[:n]
                if not np.all(np.isfinite(rate)) or np.any(rate <= 0):
                    return math.inf
                if abs(mean[n]) > 1e-9 * max(1.0, abs(mean[n + 1])):
                    return math.inf
                value = float(mean[n + 1] - np.sum(np.log(rate)))
            return value if math.isfinite(value) else math.inf

        levels = (0.1, 1.0, 1 / n, 2.0 * n, 0.3 / end, 3 / end, 30 / end, n / end)
        scored = []
        for combo in itertools.product(levels, repeat=len(formula.params)):
            value = nll(combo)
            if math.isfinite(value):
                scored.append((value, combo))
        if not scored:
            raise ValueError("找不到可行的初值：m(0) 应为 0，且强度在观测区间内应为正")
        scored.sort(key=lambda item: item[0])

        def objective(z: np.ndarray) -> float:
            return nll(np.exp(z)) if np.all(np.abs(z) < 300) else math.inf

        best = None
        for _value, combo in scored[:3]:
            polished = minimize(
                objective,
                np.log(combo),
                method="Nelder-Mead",
                options={"maxiter": 1500, "xatol": 1e-4, "fatol": 1e-7},
            )
            if best is None or polished.fun < best.fun:
                best = polished
        start = np.exp(_newton(objective, np.asarray(best.x)))
        return EstimationProblem(
            formula.params,
            nll,
            start,
            tuple((-math.inf, math.inf) for _ in formula.params),
            profile=lambda: start,
        )

    def fit(self, data: EventData | GroupedData, config: FitConfig) -> FitResult:
        """Fit, then refuse estimates the likelihood does not determine."""
        result = super().fit(data, config)
        status, reason = result.status, ""
        if status is FitStatus.OK:
            if result.std_err is None:
                reason = "似然在估计点不是严格极大（Hessian 不正定），参数不可辨识"
            else:
                worst = max(result.std_err[k] / abs(v) for k, v in result.params.items())
                if not worst <= MAX_RELATIVE_SE:
                    reason = f"参数的相对标准误达 {worst:.3g}，几乎不可辨识"
            if not reason:
                return result
            status = FitStatus.NOT_IDENTIFIABLE
        # A user formula has no known boundary meaning, so a non-OK fit keeps no numbers.
        result = FitResult(
            result.model,
            {},
            None,
            math.nan,
            math.nan,
            result.n_obs,
            status,
            (*result.warnings, reason) if reason else result.warnings,
            result.solver,
            result.elapsed_s,
        )
        self.fit_result = result
        self._n = 0
        return result

    def mean_value(self, t: float) -> float:
        """m(t) from the formula."""
        if t < 0:
            raise ValueError("time must be nonnegative")
        return float(self.formula.dual(t, self._params())[0])

    def intensity(self, t: float) -> float:
        """λ(t) = m'(t), exact."""
        if t < 0:
            raise ValueError("time must be nonnegative")
        return float(self.formula.dual(t, self._params())[1])

    def inverse_mean(self, count: float) -> float | None:
        """Solve m(t) = count; ``None`` when not reached within the search range."""
        if count < 0:
            raise ValueError("count must be nonnegative")
        if count == 0:
            return 0.0
        high = 1.0
        for _ in range(200):
            value = self.mean_value(high)
            if not math.isfinite(value):
                raise OverflowError("均值函数超出数值范围")
            if value >= count:
                return float(brentq(lambda x: self.mean_value(x) - count, 0.0, high, xtol=1e-9))
            high *= 2
            if high > 1e15:
                return None
        return None

    def describe(self) -> ModelCard:
        """Identity of the user formula."""
        return ModelCard(
            self.name,
            f"自定义公式 {self.formula.expression}",
            "classical",
            ("NHPP；均值函数由用户给出，适用性由用户负责",),
            {"均值": self.formula.expression},
            {name: "自定义参数（> 0）" for name in self.formula.params},
        )


def structure_issue(formula: Formula) -> str:
    """Why no parameter values make this a mean function, or an empty string.

    Independent of any fit: some parameter values must give m(0) = 0, finite values and
    a strictly positive intensity on (0, 1].
    """
    grid = np.linspace(0.0, 1.0, 41)
    levels = (0.05, 0.3, 1.0, 3.0, 20.0)
    reasons = set()
    for combo in itertools.product(levels, repeat=len(formula.params)):
        values = dict(zip(formula.params, combo, strict=True))
        mean, rate = formula.dual(grid, values)
        if not np.all(np.isfinite(mean)) or not np.all(np.isfinite(rate[1:])):
            reasons.add("取值不是有限实数")
        elif abs(mean[0]) > 1e-9 * max(1.0, abs(mean[-1])):
            reasons.add("m(0) 不为 0")
        elif np.any(rate[1:] <= 0):
            reasons.add("强度不总为正")
        else:
            return ""
    return "没有找到能构成均值函数的参数：" + "、".join(sorted(reasons))


def formula_model(key: str, expression: str) -> type[FormulaNHPP]:
    """Model class for ``expression``; instances are named ``KEY``."""
    if not KEY_PATTERN.fullmatch(key):
        raise FormulaError("名称须为 2–16 位小写字母、数字或下划线，并以字母开头")
    formula = Formula(expression)
    return type(f"Formula_{key}", (FormulaNHPP,), {"name": key.upper(), "formula": formula})
