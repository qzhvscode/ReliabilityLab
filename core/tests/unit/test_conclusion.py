"""H4 conclusion card: quantities, delta method, covariance and refusals (C1–C5)."""

import math

import numpy as np
import pytest

from reliabilitylab.data.contracts import from_failure_times, from_intervals
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.decision.conclusion import (
    MAX_BOOTSTRAP,
    SUPPORTED,
    _bootstrap_interval,
    conclusion_card,
    time_to_target,
)
from reliabilitylab.models.go import GO
from reliabilitylab.models.jm import JM
from reliabilitylab.models.mo import MO
from reliabilitylab.solvers import default_fit_config

MISSION = 5.5


def _ntds_26():
    return from_intervals(load_dataset("ntds").intervals[:26], unit="days")


def _quantity(card, key):
    return next(item for item in card.quantities if item.key == key)


def test_remaining_failures_match_golden_counts():
    """C1: GO a − 26 ≈ 7.99 and JM N₀ − 26 ≈ 5.22 on the first 26 NTDS intervals."""
    data = _ntds_26()
    go = conclusion_card(data, "GO", mission=MISSION, bootstrap=20)
    jm = conclusion_card(data, "JM", mission=MISSION, bootstrap=20)

    go_fit = GO().fit(data, default_fit_config())
    jm_fit = JM().fit(data, default_fit_config())
    assert go_fit.params["a"] == pytest.approx(33.993503, abs=1e-5)
    assert _quantity(go, "remaining_failures").value == pytest.approx(33.993503 - 26, abs=1e-5)
    assert _quantity(jm, "remaining_failures").value == pytest.approx(5.22, abs=0.01)
    assert _quantity(jm, "remaining_failures").value == pytest.approx(
        jm_fit.params["N0"] - 26, rel=1e-12
    )


def test_closed_form_matches_the_numeric_root():
    """C2: GO's two τ formulas agree with the generic root to 1e-8 relative."""
    data = _ntds_26()
    model = GO()
    fit = model.fit(data, default_fit_config())
    card = conclusion_card(data, "GO", mission=MISSION, bootstrap=10, fit=fit)
    intensity_target = 0.5 * _quantity(card, "current_intensity").value

    card = conclusion_card(
        data,
        "GO",
        mission=MISSION,
        target_intensity=intensity_target,
        bootstrap=10,
        fit=fit,
    )
    for key, target in (
        ("time_to_target_reliability", 0.9),
        ("time_to_target_intensity", intensity_target),
    ):
        closed = _quantity(card, key).value
        numeric = time_to_target(key, model, data, mission=MISSION, target=target)
        assert closed is not None and numeric is not None
        assert abs(closed - numeric) / max(abs(numeric), 1e-12) < 1e-8


def test_already_met_and_unreachable_targets_are_explicit():
    """C3: τ = 0 for a met target, MO has no remaining count, JM can need too many removals."""
    data = _ntds_26()

    met = conclusion_card(data, "GO", mission=MISSION, target_reliability=0.05, bootstrap=10)
    wait = _quantity(met, "time_to_target_reliability")
    assert wait.value == 0.0
    assert wait.delta is None
    assert "已达标" in wait.note

    mo = conclusion_card(data, "MO", mission=MISSION, bootstrap=10)
    remaining = _quantity(mo, "remaining_failures")
    assert remaining.value is None
    assert "不适用" in remaining.note and "m(∞)=∞" in remaining.note

    jm = conclusion_card(
        data,
        "JM",
        mission=MISSION,
        target_reliability=0.999999,
        bootstrap=10,
    )
    unreachable = _quantity(jm, "time_to_target_reliability")
    assert unreachable.value is None
    assert "达不到" in unreachable.note


def test_covariance_reproduces_standard_errors_exactly():
    """C4: std_err keeps the pre-refactor values; its diagonal squares to it.

    The expression in ``_finalize`` is unchanged. The golden comparison uses
    ``rel=1e-7`` because the numerical Hessian differs between BLAS builds: CI
    reports 0.021414844078828044 for MO's theta where Windows gives
    0.021414843966030148 (5e-9 relative). A real change of scale or a mix-up in
    the log transform is far larger than that.
    """
    data = load_dataset("ntds")
    expected = {
        "GO": {"a": 6.010550542579102, "b": 0.0009361473230267204},
        "JM": {"N0": 0.9484699648903565, "phi": 0.0009997530497902034},
        "MO": {"lambda0": 0.10025864026145502, "theta": 0.021414843966030148},
    }
    for name, reference in expected.items():
        fit = {"GO": GO, "JM": JM, "MO": MO}[name]().fit(data, default_fit_config())
        assert fit.status.value == "ok"
        assert fit.std_err == pytest.approx(reference, rel=1e-7)
        assert fit.covariance is not None
        diagonal = np.diag(np.asarray(fit.covariance))
        for index, parameter in enumerate(fit.params):
            assert diagonal[index] == pytest.approx(fit.std_err[parameter] ** 2, rel=1e-12)
        matrix = np.asarray(fit.covariance)
        assert np.allclose(matrix, matrix.T, rtol=1e-12, atol=1e-15)


def test_covariance_is_none_when_the_fit_is_not_ok():
    """C4: a non-OK fit reports no covariance instead of an invented one."""
    intervals = np.geomspace(500.0, 1.0, 25)
    data = from_failure_times(np.cumsum(intervals), unit="hours")
    fit = JM().fit(data, default_fit_config())
    assert fit.status.value != "ok"
    assert fit.covariance is None
    with pytest.raises(ValueError, match="不出结论卡"):
        conclusion_card(data, "JM", mission=1.0, bootstrap=10)


def test_delta_gradient_matches_the_analytic_one_for_intensity():
    """C5: GO's λ(T) interval equals Var = ∇ᵀ Cov ∇ with the textbook gradient."""
    data = _ntds_26()
    model = GO()
    fit = model.fit(data, default_fit_config())
    card = conclusion_card(data, "GO", mission=MISSION, bootstrap=10, fit=fit)
    intensity = _quantity(card, "current_intensity")
    a, b = fit.params["a"], fit.params["b"]
    end = data.end_time
    gradient = np.array([b * math.exp(-b * end), a * math.exp(-b * end) * (1 - b * end)])
    # The interval is built on log λ, so the gradient is ∂λ/∂θ divided by λ.
    gradient = gradient / intensity.value
    variance = float(gradient @ np.asarray(fit.covariance) @ gradient)
    centre = math.log(intensity.value)
    half = 1.959963984540054 * math.sqrt(variance)
    assert intensity.delta[0] == pytest.approx(math.exp(centre - half), rel=1e-6)
    assert intensity.delta[1] == pytest.approx(math.exp(centre + half), rel=1e-6)


def test_delta_step_is_relative_for_tiny_parameters():
    """Review: sys1's b = 3.48e-5 made an absolute 1e-5 step 29% of the parameter.

    The interval must match the analytic gradient to 1e-6 relative, which an
    absolute step cannot achieve for λ(T) on sys1.
    """
    data = load_dataset("sys1")
    mission = float(np.median(data.intervals))
    fit = GO().fit(data, default_fit_config())
    card = conclusion_card(data, "GO", mission=mission, bootstrap=5, fit=fit)
    intensity = _quantity(card, "current_intensity")
    a, b = fit.params["a"], fit.params["b"]
    end = data.end_time
    gradient = np.array([b * math.exp(-b * end), a * math.exp(-b * end) * (1 - b * end)])
    gradient = gradient / intensity.value
    variance = float(gradient @ np.asarray(fit.covariance) @ gradient)
    half = 1.959963984540054 * math.sqrt(variance)
    centre = math.log(intensity.value)
    assert intensity.delta[0] == pytest.approx(math.exp(centre - half), rel=1e-6)
    assert intensity.delta[1] == pytest.approx(math.exp(centre + half), rel=1e-6)


def test_unreachable_bootstrap_groups_are_positive_infinity():
    """Review: τ = None is +∞, not a missing value; >2.5% makes the upper limit None."""
    finite = [1.0 + index for index in range(190)]
    interval, note = _bootstrap_interval(finite, 200, 10, "time_to_target_reliability")
    assert interval is not None and interval[0] > 0
    assert interval[1] is None
    assert "10/200" in note and "上端不存在" in note

    interval, note = _bootstrap_interval(finite, 200, 4, "time_to_target_reliability")
    assert interval is not None and interval[1] is not None
    assert "4/200" in note


def test_card_reports_the_unreachable_share(monkeypatch):
    """A card wires the +∞ share into the quantity note and the null upper limit."""
    import reliabilitylab.decision.conclusion as module

    def fake_bootstrap(kind, fit, data, keys, **kwargs):
        samples = {key: [10.0] * 190 for key in keys}
        unreachable = {key: (10 if key.startswith("time_to_target") else 0) for key in keys}
        return samples, 0, {key: 0 for key in keys}, unreachable, 0.0

    monkeypatch.setattr(module, "_bootstrap", fake_bootstrap)
    card = conclusion_card(_ntds_26(), "GO", mission=MISSION, bootstrap=200)
    wait = _quantity(card, "time_to_target_reliability")
    assert wait.bootstrap is not None
    assert wait.bootstrap[0] == pytest.approx(10.0)
    assert wait.bootstrap[1] is None
    assert "10/200" in wait.note


def test_unsupported_inputs_are_refused():
    """Capacity table and option checks: no card for grouped data, other models or bad B."""
    grouped = load_dataset("tohma")
    with pytest.raises(ValueError, match="事件数据"):
        conclusion_card(grouped, "GO", mission=1.0, bootstrap=10)

    data = _ntds_26()
    with pytest.raises(ValueError, match="能力表"):
        conclusion_card(data, "ARIMA", mission=1.0, bootstrap=10)
    with pytest.raises(ValueError, match="bootstrap"):
        conclusion_card(data, "GO", mission=1.0, bootstrap=MAX_BOOTSTRAP + 1)
    with pytest.raises(ValueError, match="mission"):
        conclusion_card(data, "GO", mission=0.0, bootstrap=10)
    with pytest.raises(ValueError, match="target_reliability"):
        conclusion_card(data, "GO", mission=1.0, target_reliability=1.0, bootstrap=10)
    assert set(SUPPORTED) == {"JM", "GO", "MO", "ISS"}


def test_card_records_scope_assumptions_and_seed():
    """The card says it uses all observations and does not enter any ranking."""
    card = conclusion_card(_ntds_26(), "GO", mission=MISSION, dataset="ntds", bootstrap=20, seed=7)
    assert card.seed == 7 and card.bootstrap_b == 20
    assert card.n == 26 and card.censored is False
    assert any("不参与评测排名" in item for item in card.assumptions)
    assert [item.key for item in card.quantities][:3] == [
        "remaining_failures",
        "current_intensity",
        "mission_reliability",
    ]
