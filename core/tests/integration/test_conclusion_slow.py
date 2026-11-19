"""H4 coverage simulation and real-data cards (C6–C7)."""

import numpy as np
import pytest

from reliabilitylab.data.contracts import from_failure_times
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.decision.conclusion import conclusion_card
from reliabilitylab.models.go import GO
from reliabilitylab.solvers import default_fit_config
from reliabilitylab.validation.profile import go_profile

A, B, END = 100.0, 0.02, 200.0
"""Known GO parameters for the coverage simulation; true remaining count a·e^(−bT)."""


def _sample(rng):
    """Time-censored GO sample: N ~ Poisson(m(T)) and N draws from λ(t)/m(T)."""
    mass = A * (-np.expm1(-B * END))
    count = int(rng.poisson(mass))
    marks = np.sort(rng.uniform(0.0, mass, count))
    times = -np.log1p(-marks / A) / B
    return from_failure_times(times, end_time=END, unit="h")


@pytest.mark.slow
def test_delta_interval_coverage_for_remaining_failures():
    """C6: 300 known-parameter samples cover a − m(T) at roughly the nominal 95%."""
    rng = np.random.default_rng(20261116)
    true_remaining = A * np.exp(-B * END)
    covered = 0
    valid = 0
    for _ in range(300):
        data = _sample(rng)
        try:
            card = conclusion_card(
                data,
                "GO",
                mission=5.0,
                target_reliability=None,
                bootstrap=1,
            )
        except ValueError:
            continue
        item = next(entry for entry in card.quantities if entry.key == "remaining_failures")
        if item.value is None or item.delta is None:
            continue
        valid += 1
        covered += item.delta[0] <= true_remaining <= item.delta[1]
    coverage = covered / valid
    print(f"delta 覆盖率 {coverage:.3f}（{covered}/{valid}）")
    assert valid >= 290
    assert 0.88 <= coverage <= 0.99


@pytest.mark.slow
def test_bootstrap_interval_coverage_on_a_small_sample():
    """C6: a small B spot-check on 30 samples also covers the true value often enough."""
    rng = np.random.default_rng(7)
    true_remaining = A * np.exp(-B * END)
    covered = 0
    valid = 0
    for _ in range(30):
        data = _sample(rng)
        try:
            card = conclusion_card(
                data,
                "GO",
                mission=5.0,
                target_reliability=None,
                bootstrap=50,
            )
        except ValueError:
            continue
        item = next(entry for entry in card.quantities if entry.key == "remaining_failures")
        if item.value is None or item.bootstrap is None:
            continue
        valid += 1
        covered += item.bootstrap[0] <= true_remaining <= item.bootstrap[1]
    coverage = covered / valid
    print(f"bootstrap 覆盖率 {coverage:.3f}（{covered}/{valid}）")
    assert valid >= 25
    assert coverage >= 0.75


@pytest.mark.slow
@pytest.mark.parametrize("dataset", ["sys1", "ntds"])
def test_real_data_cards_agree_with_the_profiles(dataset):
    """C7: GO and JM cards on sys1/NTDS, with the GO interval cross-checked by T5.3."""
    data = load_dataset(dataset)
    mission = float(np.median(data.intervals))
    cards = {
        name: conclusion_card(data, name, mission=mission, dataset=dataset, bootstrap=200)
        for name in ("GO", "JM")
    }
    for name, card in cards.items():
        assert card.status == "ok" and card.bootstrap_b == 200
        for item in card.quantities:
            if item.value is None or item.bootstrap is None:
                continue
            lower, upper = item.bootstrap
            assert lower is not None
            # An upper limit may be absent when unreachable groups fill the tail.
            assert upper is None or lower <= upper
        remaining = next(entry for entry in card.quantities if entry.key == "remaining_failures")
        assert remaining.value is not None and remaining.value > 0
        print(
            f"{dataset} {name}: 剩余 {remaining.value:.4f} "
            f"delta {remaining.delta} bootstrap {remaining.bootstrap} "
            f"失败 {card.bootstrap_failed}/200 用时 {card.bootstrap_elapsed_s:.2f}s"
        )
        for item in card.quantities:
            print(f"  {item.key}: {item.value} delta={item.delta} bootstrap={item.bootstrap}")

    # The profile interval for ``a`` and the card's remaining-failure interval
    # describe the same parameter, so they must overlap after adding n back.
    a_profile, _, _ = go_profile(data)
    remaining = next(entry for entry in cards["GO"].quantities if entry.key == "remaining_failures")
    fit = GO().fit(data, default_fit_config())
    implied = [value + data.n for value in remaining.bootstrap]
    lower = -np.inf if a_profile.interval.lower is None else a_profile.interval.lower
    upper = np.inf if a_profile.interval.upper is None else a_profile.interval.upper
    assert implied[1] >= lower and implied[0] <= upper
    print(
        f"{dataset} GO a: 剖面 [{a_profile.interval.lower}, {a_profile.interval.upper}]；"
        f"bootstrap 剩余+n [{implied[0]:.3f}, {implied[1]:.3f}]；MLE {fit.params['a']:.3f}"
    )
