"""Numeric text matching is precision-aware and reports misses explicitly."""

from decimal import Decimal

import pytest

from reliabilitylab.decision.numbercheck import check_numbers


def test_formats_precision_and_offsets():
    text = "故障估计 1,235，可靠度 95.0%，误差 −1.24e−3。另记 2026。"
    result = check_numbers(
        text, {"estimates": [{"faults": 1234.6, "r": 0.95002, "error": -0.001237}]}
    )
    assert [m.text for m in result.matches] == ["1,235", "95.0%", "−1.24e−3", "2026"]
    assert [m.significant_digits for m in result.matches] == [4, 3, 3, 4]
    assert [m.source for m in result.matches] == [
        "$.estimates[0].faults",
        "$.estimates[0].r",
        "$.estimates[0].error",
        None,
    ]
    assert all(text[m.start : m.end] == m.text for m in result.matches)
    assert (result.n_matched, result.n_unmatched) == (3, 1)
    assert "不能判断推理" in result.limitation


def test_changed_numbers_are_unmatched():
    reference = {"a": 33.993503, "b": 0.00579016, "groups": 111}
    assert check_numbers("a=33.9935，b=0.005790，分组数 111", reference).n_unmatched == 0
    wrong = check_numbers("a=33.9937，b=0.005710，分组数 112", reference)
    assert wrong.n_unmatched == 3
    assert all(match.source is None for match in wrong.matches)


@pytest.mark.parametrize("candidate", [True, "1", float("nan"), float("inf")])
def test_only_finite_numeric_leaves_match(candidate):
    result = check_numbers("1", {"value": candidate})
    assert result.n_unmatched == 1


def test_zero_and_explicit_trailing_digits():
    result = check_numbers("0，10，10.0，1.0e2", [Decimal("0.0001"), 10.4, 100.4])
    assert [match.source for match in result.matches] == [None, "$[1]", None, "$[2]"]
    assert check_numbers("0.00", {"zero": 0}).n_matched == 1
