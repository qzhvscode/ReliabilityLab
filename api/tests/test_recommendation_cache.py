"""Recommendation cache: reused for identical data, never across different readings."""

import pytest
from reliabilitylab.data.contracts import from_failure_times, from_intervals

from reliabilitylab_api import main

VALUES = [10.0, 20.0, 35.0, 60.0, 90.0, 130.0]


@pytest.fixture
def calls(monkeypatch):
    seen = []

    def fake(data, *, scope):
        seen.append(data)
        return object()

    monkeypatch.setattr(main, "recommend", fake)
    main._RECOMMENDATIONS.clear()
    yield seen
    main._RECOMMENDATIONS.clear()


def test_identical_data_is_computed_once(calls):
    data = from_failure_times(VALUES, unit="h")
    first = main.cached_recommendation("d", "upload", "sha", data)
    assert main.cached_recommendation("d", "upload", "sha", data) is first
    assert len(calls) == 1


def test_key_separates_checksum_unit_and_censoring(calls):
    main.cached_recommendation("d", "upload", "a", from_failure_times(VALUES, unit="h"))
    main.cached_recommendation("d", "upload", "b", from_failure_times(VALUES, unit="h"))
    main.cached_recommendation("d", "upload", "a", from_failure_times(VALUES, unit="s"))
    main.cached_recommendation(
        "d", "upload", "a", from_failure_times(VALUES, 500.0, unit="h")
    )
    main.cached_recommendation("d", "upload", "a", from_intervals(VALUES, unit="h"))
    assert len(calls) == 5


def test_cache_is_bounded(calls, monkeypatch):
    monkeypatch.setattr(main, "_RECOMMENDATION_LIMIT", 2)
    data = from_failure_times(VALUES, unit="h")
    for sha in ("a", "b", "c"):
        main.cached_recommendation("d", "upload", sha, data)
    assert len(main._RECOMMENDATIONS) == 2
