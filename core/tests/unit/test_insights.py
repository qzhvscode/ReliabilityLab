"""Findings must follow the statistics: significance, missing evidence and levels."""

from dataclasses import replace

import pytest

from reliabilitylab.data.eda import summarize
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.decision.conclusion import conclusion_card
from reliabilitylab.decision.insights import (
    ModelScore,
    accuracy_findings,
    calibration_findings,
    coverage_finding,
    dataset_findings,
    likelihood_finding,
    release_findings,
    residual_findings,
)
from reliabilitylab.validation.recommend import recommend


def _codes(items):
    return {item.code for item in items}


def _dataset(name):
    data = load_dataset(name)
    return dataset_findings(summarize(data), recommend(data))


@pytest.mark.parametrize(
    ("name", "text", "codes"),
    [
        ("sys1", "在增长", {"zero_intervals", "recommendation", "fit_at_boundary"}),
        ("tohma", "S 型", {"recommendation"}),
        ("sys1g", "S 型", {"trend_critical", "fit_not_identifiable"}),
        ("ss2", "没有检出显著", {"recommendation", "coarse_clock"}),
    ],
)
def test_dataset_findings_follow_the_recommendation(name, text, codes):
    findings = _dataset(name)
    assert text in findings[0].statement
    assert codes <= _codes(findings)
    assert all(item.statement and item.method and item.principle for item in findings)


def test_statement_never_says_growth_when_trend_is_stable():
    assert "在增长" not in _dataset("ss2")[0].statement


def test_residual_statement_matches_the_test_outcome():
    """The page once said "independent" for p = 0.02; the rule must reject."""
    assert _codes(residual_findings("GO", 68, 0.017, 10, -2.93)) == {"residual_dependent"}
    assert _codes(residual_findings("A", 68, 0.4, 10, 2.5)) == {"residual_dependent"}
    only = residual_findings("A", 68, 0.4, 10, 0.3)[0]
    assert only.code == "residual_not_rejected" and "没有发现" in only.statement
    assert residual_findings("A", 6, None, None, None) == ()


def test_direction_is_claimed_only_when_significant():
    biased = calibration_findings("JM", 68, (0.209, 0.0043, "偏乐观"), None)[0]
    assert biased.level == "warning" and "偏乐观" in biased.statement
    fine = calibration_findings("MO", 68, (0.087, 0.65, "偏乐观"), (0.1, 0.49))
    assert len(fine) == 1
    assert fine[0].code == "u_not_rejected" and "偏乐观" not in fine[0].statement
    assert calibration_findings("BP", 0, None, None) == ()
    assert "y_drift" in _codes(calibration_findings("A", 68, None, (0.2, 0.007)))


def test_accuracy_reports_disagreement_few_points_and_low_r2():
    rows = [
        ModelScore("MO", 68, 764.0, 1272.0, 4.9, 0.036),
        ModelScore("ARIMA", 68, 790.0, 1392.0, 2.98, -0.15),
        ModelScore("GO", 68, 896.0, 1270.0, 7.9, 0.0396),
    ]
    found = {item.code: item for item in accuracy_findings(rows, 68, scope="严格层")}
    assert found["best_mae"].model == "MO"
    assert "ARIMA" in found["metrics_disagree"].method and "GO" in found["metrics_disagree"].method
    assert found["low_r2"].model == "GO"
    assert "few_points" not in found
    # ISS degenerates to GO on sys1: equal scores are a tie, not a winner.
    tied = accuracy_findings(
        [
            ModelScore("GO", 10, 5.0, 7.0, 1.0, 0.5),
            ModelScore("ISS", 10, 5.0 + 1e-6, 7.0 - 1e-6, 1.0, 0.5),
        ],
        10,
        scope="严格层",
    )
    assert "GO、ISS" in tied[0].statement and "并列" in tied[0].statement
    assert tied[0].model is None and "metrics_disagree" not in _codes(tied)
    assert "few_points" in _codes(accuracy_findings(rows, 7, scope="严格层"))
    assert accuracy_findings(rows[:1], 68, scope="严格层") == ()


def test_coverage_and_likelihood():
    assert coverage_finding("GO", "ok", 36, 36) is None
    assert coverage_finding("JM", "ok", 6, 36).level == "warning"
    assert coverage_finding("GO", "ok", 33, 36).level == "notice"
    best = likelihood_finding({"GO": -545.0, "MO": -538.5, "BP": None}, 68)
    assert best.model == "MO" and best.evidence["ln_plr"] == pytest.approx(6.5)
    assert likelihood_finding({"GO": -1.0}, 68) is None


def test_release_findings_cover_reached_unreachable_and_unreliable():
    card = conclusion_card(load_dataset("sys1"), "GO", mission=285.5, bootstrap=40)
    found = {item.code: item for item in release_findings(card)}
    assert "已达标" in found["target"].statement
    assert "bootstrap_unreliable" not in found

    wait = next(q for q in card.quantities if q.key == "time_to_target_reliability")
    rest = tuple(q for q in card.quantities if q is not wait)
    uncertain = replace(card, quantities=(*rest, replace(wait, bootstrap=(0.0, None))))
    assert "target_uncertain" in _codes(release_findings(uncertain))
    never = replace(card, quantities=(*rest, replace(wait, value=None, bootstrap=None)))
    target = next(f for f in release_findings(never) if f.code == "target")
    assert target.level == "warning" and "达不到" in target.statement
    shaky = replace(card, bootstrap_failed=20)
    assert "bootstrap_unreliable" in _codes(release_findings(shaky))


def test_mo_has_no_remaining_failures():
    card = conclusion_card(load_dataset("sys1"), "MO", mission=285.5, bootstrap=20)
    remaining = next(f for f in release_findings(card) if f.code == "remaining")
    assert "不能给出" in remaining.statement and "不适用" in remaining.method
