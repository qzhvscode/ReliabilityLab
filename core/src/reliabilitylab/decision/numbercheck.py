"""Check whether numbers in text occur among computed result values."""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext

LIMITATION = (
    "仅核对数字是否出现在结果中，不能判断推理是否正确。"
    "一至两位有效数字的弱匹配不算证实。未匹配的序号、年份和页码需要人工确认。"
)
_NUMBER = re.compile(
    r"(?<![A-Za-z0-9_.])"
    r"(?P<number>[+−-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?"
    r"(?:[eE][+−-]?[0-9]{1,5})?)"
    r"(?P<percent>[ \t]*[%％])?"
)


@dataclass(frozen=True)
class NumberMatch:
    """One text span, using Python Unicode code-point offsets."""

    text: str
    start: int
    end: int
    significant_digits: int
    source: str | None
    weak: bool


@dataclass(frozen=True)
class NumberCheck:
    """Match per occurrence plus totals and a scope statement."""

    matches: tuple[NumberMatch, ...]
    n_matched: int
    n_unmatched: int
    n_weak: int
    limitation: str = LIMITATION


def _values(result: object, path: str = "$") -> Iterator[tuple[str, Decimal]]:
    if isinstance(result, (int, float, Decimal)) and not isinstance(result, bool):
        value = Decimal(str(result))
        if value.is_finite():
            yield path, value
    elif isinstance(result, Mapping):
        for key, value in result.items():
            yield from _values(value, f"{path}.{key}")
    elif isinstance(result, Sequence) and not isinstance(result, (str, bytes, bytearray)):
        for index, value in enumerate(result):
            yield from _values(value, f"{path}[{index}]")


def check_numbers(text: str, result: object) -> NumberCheck:
    """Compare written numbers to native numeric leaves at their written precision.

    Percentages are compared as proportions. Explicit trailing zeros count
    toward precision. Written zero is matched exactly. One deterministic
    source is returned per occurrence, in traversal order. Booleans, strings
    and nonfinite result values are excluded.
    """
    # The left boundary also rejects a sign glued to a preceding digit.
    # The next match starts at the unsigned date or range component.
    values = list(_values(result))
    # Cache each precision separately so long reports do not scan all source
    # values again for every number they contain.
    indices: dict[int, dict[Decimal, str]] = {}
    matches = []
    for match in _NUMBER.finditer(text):
        literal = match["number"].replace("−", "-").replace(",", "")
        value = Decimal(literal)
        digits = len(value.as_tuple().digits)
        if match["percent"]:
            # Divide by 100 exactly, even for a long written coefficient.
            value = Decimal(
                (value.as_tuple().sign, value.as_tuple().digits, value.as_tuple().exponent - 2)
            )
        if digits not in indices:
            by_value: dict[Decimal, str] = {}
            with localcontext() as context:
                context.prec = digits
                for path, candidate in values:
                    by_value.setdefault(+candidate, path)
            indices[digits] = by_value
        matches.append(
            NumberMatch(
                match[0],
                match.start(),
                match.end(),
                digits,
                indices[digits].get(value),
                digits <= 2,
            )
        )
    matched = sum(match.source is not None for match in matches)
    weak = sum(match.weak and match.source is not None for match in matches)
    return NumberCheck(tuple(matches), matched, len(matches) - matched, weak)
