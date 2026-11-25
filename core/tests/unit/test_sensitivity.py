"""Sensitivity curve: agrees with the card, monotone, explicit when unreachable."""

import math

import pytest

from reliabilitylab.data.contracts import from_intervals
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.decision.conclusion import conclusion_card
from reliabilitylab.decision.sensitivity import sensitivity_curve, target_grid


@pytest.fixture(scope="module")
def ntds26():
    data = load_dataset("ntds")
    return from_intervals(data.intervals[:26], unit=data.unit)


@pytest.mark.parametrize("model", ["GO", "MO", "JM"])
def test_point_and_interval_equal_the_card(ntds26, model):
    card = conclusion_card(ntds26, model, mission=7.0, target_reliability=0.9, bootstrap=2)
    wait = next(q for q in card.quantities if q.key == "time_to_target_reliability")
    point = sensitivity_curve(ntds26, model, mission=7.0, targets=[0.9]).points[0]
    assert point.wait == pytest.approx(wait.value, rel=1e-12)
    assert (point.lower, point.upper) == pytest.approx(wait.delta, rel=1e-9)


def test_go_is_closed_form_and_monotone(ntds26):
    curve = sensitivity_curve(ntds26, "GO", mission=7.0)
    a, b, end = 33.993503, 0.00579016, 250.0
    for point in curve.points:
        ratio = a * -math.expm1(-b * 7.0) / -math.log(point.target)
        assert point.wait == pytest.approx(max(0.0, math.log(ratio) / b - end), abs=1e-2)
    waits = [point.wait for point in curve.points]
    assert waits == sorted(waits)
    reached = [point for point in curve.points if point.wait == 0]
    assert reached and all(p.lower is None and "已达标" in p.note for p in reached)


def test_unreachable_target_is_none_with_reason(ntds26):
    point = sensitivity_curve(ntds26, "JM", mission=1e4, targets=[0.999999]).points[0]
    assert point.wait is None and point.upper is None and "达不到" in point.note


def test_invalid_inputs_are_rejected(ntds26):
    assert target_grid()[0] == pytest.approx(0.5) and target_grid()[-1] == pytest.approx(0.999)
    with pytest.raises(ValueError):
        sensitivity_curve(ntds26, "BP", mission=7.0)
    with pytest.raises(ValueError):
        sensitivity_curve(ntds26, "GO", mission=0.0)
    with pytest.raises(ValueError):
        sensitivity_curve(ntds26, "GO", mission=7.0, targets=[1.0])
    with pytest.raises(ValueError):
        sensitivity_curve(load_dataset("tohma"), "GO", mission=7.0)
