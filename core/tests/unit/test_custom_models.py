"""Formula models, admission tests and plugins."""

import math
from dataclasses import replace

import numpy as np
import pytest

from reliabilitylab.data.contracts import from_intervals
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.experiment import ExperimentSpec, run_experiment
from reliabilitylab.extensions import check_formula, check_key, load_plugin_file
from reliabilitylab.models.base import FitStatus, PredStatus
from reliabilitylab.models.formula import Formula, FormulaError, formula_model
from reliabilitylab.models.go import GO
from reliabilitylab.models.mo import MO
from reliabilitylab.models.registry import (
    builtin_registry,
    model_registry,
    register_model,
    unregister_model,
)
from reliabilitylab.solvers import default_fit_config
from reliabilitylab.validation.admission import admit, reference_data
from reliabilitylab.validation.rolling import RollingSpec

CONFIG = default_fit_config(0)
DELAYED = "a*(1-(1+b*t)*exp(-b*t))"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "a*(",
        "__import__('os').system('x')",
        "a.b*t",
        "a[0]*t",
        "exec(t)",
        "(lambda: 1)()",
        "a if t else b",
        "a*b",
        "t",
        "exp(a, t)",
        "a*t*1e400",
        "a*t*'x'",
        "a*t*True",
        "p*q*r*s*u*t",
        "a*t" + "+a*t" * 60,
        "+" * 150 + "a*t",
        "exp*t*a",
    ],
)
def test_only_plain_arithmetic_is_accepted(text):
    with pytest.raises(FormulaError):
        Formula(text)


@pytest.mark.parametrize(
    "text",
    [
        "a*(1-exp(-b*t))",
        DELAYED,
        "a*(1-exp(-b*t^c))",
        "log1p(a*b*t)/b",
        "a*tanh(b*t)/(1+sqrt(c*t))",
    ],
)
def test_derivative_is_exact(text):
    formula = Formula(text)
    values = {name: 0.7 + 0.3 * i for i, name in enumerate(formula.params)}
    t, h = np.array([0.4, 1.3, 2.9]), 1e-6
    numeric = (formula.dual(t + h, values)[0] - formula.dual(t - h, values)[0]) / (2 * h)
    assert formula.dual(t, values)[1] == pytest.approx(numeric, rel=1e-7)


@pytest.mark.parametrize(("text", "builtin"), [("a*(1-exp(-b*t))", GO), ("log1p(p*q*t)/q", MO)])
@pytest.mark.parametrize("name", ["sys1", "sys2", "ntds"])
def test_formula_reproduces_the_builtin_fit(text, builtin, name):
    data = load_dataset(name)
    mine, ref = formula_model("custom", text)(), builtin()
    fit, want = mine.fit(data, CONFIG), ref.fit(data, CONFIG)
    assert fit.status is want.status is FitStatus.OK
    assert fit.log_lik == pytest.approx(want.log_lik, abs=1e-6)
    assert list(fit.params.values()) == pytest.approx(list(want.params.values()), rel=1e-3)
    a, b = mine.predict_next(data), ref.predict_next(data)
    assert a.status is b.status
    if b.point is not None:
        assert a.point == pytest.approx(b.point, rel=2e-3)


def test_delayed_s_recovers_known_parameters():
    rng = np.random.default_rng(3)
    cls = formula_model("delayed", DELAYED)
    truth = cls()
    truth.fit(reference_data(), CONFIG)
    truth.fit_result = replace(
        truth.fit_result, params={"a": 300.0, "b": 0.02}, status=FitStatus.OK
    )
    marks = np.sort(rng.uniform(0, truth.mean_value(400.0), rng.poisson(truth.mean_value(400.0))))
    times = [truth.inverse_mean(float(m)) for m in marks]
    data = from_intervals(np.diff([0.0, *times]), 400.0, unit="h")
    fit = cls().fit(data, CONFIG)
    assert fit.status is FitStatus.OK
    for key, value in {"a": 300.0, "b": 0.02}.items():
        assert abs(fit.params[key] - value) < 3 * fit.std_err[key]


def test_redundant_parameters_are_not_identifiable():
    fit = formula_model("redundant", "a*b*(1-exp(-c*t))")().fit(load_dataset("sys1"), CONFIG)
    assert fit.status is FitStatus.NOT_IDENTIFIABLE and fit.params == {} and fit.warnings


def test_no_growth_gives_no_parameters():
    rng = np.random.default_rng(1)
    data = from_intervals(rng.exponential(10.0, 60), unit="s")
    assert GO().fit(data, CONFIG).status is not FitStatus.OK
    fit = formula_model("custom", "a*(1-exp(-b*t))")().fit(data, CONFIG)
    assert fit.status is not FitStatus.OK and fit.params == {}


def test_mean_must_start_at_zero():
    fit = formula_model("shift", "a*(1-exp(-b*t))+c")().fit(load_dataset("sys1"), CONFIG)
    assert fit.status is not FitStatus.OK


@pytest.mark.parametrize("key", sorted(builtin_registry()))
def test_every_builtin_model_passes_admission(key):
    report = admit(builtin_registry()[key])
    assert report.admitted, [(c.code, c.detail) for c in report.checks if not c.passed]


@pytest.mark.parametrize(
    "text", ["a*(1-exp(-b*t))", "log1p(p*q*t)/q", "a*(1-exp(-b*t^c))", DELAYED, "a*t^b"]
)
def test_formulas_pass_admission(text):
    report = check_formula("custom", text)
    assert report.admitted, [(c.code, c.detail) for c in report.checks if not c.passed]


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("a*exp(-b*t)", "m(0) 不为 0"),
        ("-a*t", "强度不总为正"),
        ("a+b*t", "m(0) 不为 0"),
        ("a*log(t)", "有限"),
    ],
)
def test_structurally_impossible_formulas_are_refused(text, reason):
    report = check_formula("custom", text)
    assert not report.admitted and report.checks[0].code == "structure"
    assert reason in report.checks[0].detail


def test_a_model_that_never_fits_is_refused():
    """Otherwise every behavioural check would be skipped and pass vacuously."""
    report = check_formula("custom", "a*b*(1-exp(-c*t))")
    assert not report.admitted
    assert [c.code for c in report.checks if not c.passed] == ["fit"]


@pytest.mark.parametrize("text", [DELAYED, "a*(1-exp(-b*t^c))", "a*t^b"])
def test_formulas_converge_along_sys1(text):
    """Strong parameter correlation must not look like non-convergence."""
    data = load_dataset("sys1")
    for n in range(84, 136, 12):
        part = from_intervals(data.intervals[:n], unit=data.unit)
        fit = formula_model("custom", text)().fit(part, CONFIG)
        assert fit.status is FitStatus.OK, (n, fit.warnings)


def test_weibull_formula_without_a_finite_mle_is_refused_explicitly():
    """On 72 points of sys1 it degenerates (a → ∞) into the power law: no finite MLE."""
    data = load_dataset("sys1")
    part = from_intervals(data.intervals[:72], unit=data.unit)
    weibull = formula_model("weibull", "a*(1-exp(-b*t^c))")().estimation_problem(part)
    power = formula_model("power", "a*t^b")().estimation_problem(part)
    gap = weibull.neg_log_lik(weibull.x0) - power.neg_log_lik(power.x0)
    assert abs(gap) < 1e-4 and weibull.x0[0] > 1e5
    fit = formula_model("weibull", "a*(1-exp(-b*t^c))")().fit(part, CONFIG)
    assert fit.status is not FitStatus.OK and fit.params == {} and fit.warnings


class _Peeks(GO):
    """Remembers the longest history it has seen."""

    name = "PEEK"
    longest = 0.0

    def predict_next(self, history):
        self.longest = max(self.longest, float(history.times[-1]))
        out = super().predict_next(history)
        return replace(out, point=out.point + self.longest) if out.point else out


class _Nan(GO):
    name = "NANP"

    def predict_next(self, history):
        out = super().predict_next(history)
        return replace(out, point=math.nan) if out.status is PredStatus.OK else out


class _Bold(GO):
    """Predicts although the fit failed."""

    name = "BOLD"

    def predict_next(self, history):
        out = super().predict_next(history)
        return out if out.point else replace(out, status=PredStatus.OK, point=1.0)


class _WrongRate(GO):
    name = "RATE"

    def intensity(self, t):
        return 2 * super().intensity(t)


_NOISE = iter(range(1, 10**6))


class _Random(GO):
    name = "RAND"

    def predict_next(self, history):
        out = super().predict_next(history)
        return replace(out, point=out.point + next(_NOISE)) if out.point else out


@pytest.mark.parametrize(
    ("cls", "code"),
    [
        (_Peeks, "no_lookahead"),
        (_Nan, "finite"),
        (_Bold, "unfitted"),
        (_WrongRate, "mean"),
        (_Random, "deterministic"),
    ],
)
def test_bad_models_are_refused_for_the_right_reason(cls, code):
    failed = {item.code for item in admit(cls).checks if not item.passed}
    assert code in failed


def test_not_a_model_is_refused():
    assert not admit(object).admitted


@pytest.fixture
def clean_registry():
    before = set(model_registry())
    yield
    for key in set(model_registry()) - before:
        unregister_model(key)


def test_registered_formula_runs_in_rolling(clean_registry):
    register_model("delayed", formula_model("delayed", DELAYED))
    result = run_experiment(
        ExperimentSpec("sys1", ("go", "delayed"), "rolling", rolling=RollingSpec(125)),
        record_prequential=True,
    )
    points = result.results["DELAYED"].points
    assert len(points) == len(result.results["GO"].points)
    assert any(p.u is not None for p in points)
    assert set(builtin_registry()) == set(model_registry()) - {"delayed"}


def test_builtin_keys_cannot_be_replaced():
    for key in ("go", "A", "1x", "x" * 20, "ens-eq"):
        with pytest.raises(ValueError):
            check_key(key)
    with pytest.raises(ValueError):
        register_model("go", GO)


def test_plugin_file(tmp_path, clean_registry):
    good = tmp_path / "good.py"
    good.write_text(
        "from reliabilitylab.models.go import GO\n"
        "class Mine(GO):\n    name = 'MINE'\n"
        "class Bad(GO):\n    name = 'BADM'\n"
        "    def intensity(self, t):\n        return -1.0\n"
        "MODELS = {'mine': Mine, 'badm': Bad, 'go': Mine}\n",
        encoding="utf-8",
    )
    dry = load_plugin_file(good, register=False)
    assert "mine" not in model_registry() and len(dry) == 3
    results = {item.key: item for item in load_plugin_file(good)}
    assert results["mine"].admitted and "mine" in model_registry()
    assert not results["badm"].admitted and "badm" not in model_registry()
    assert "内置" in results["go"].error and model_registry()["go"] is GO

    broken = tmp_path / "broken.py"
    broken.write_text("raise RuntimeError('boom')\n", encoding="utf-8")
    assert "boom" in load_plugin_file(broken)[0].error


def test_example_plugin_is_admitted_and_exact(clean_registry):
    from pathlib import Path

    path = Path(__file__).parents[3] / "docs/examples/plugin_duane.py"
    result = load_plugin_file(path)[0]
    failed = [(c.code, c.detail) for c in result.report.checks if not c.passed]
    assert result.admitted, (result.error, failed)
    data = load_dataset("sys2")
    fit = model_registry()["duane"]().fit(data, CONFIG)
    formula = formula_model("power", "a*t^b")().fit(data, CONFIG)
    b = data.n / float(np.log(data.end_time / data.times).sum())
    assert fit.params["b"] == pytest.approx(b, rel=1e-5)
    assert formula.log_lik == pytest.approx(fit.log_lik, abs=1e-5)
