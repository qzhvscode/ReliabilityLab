import numpy as np
import pytest

from reliabilitylab.data import (
    DataKind,
    DatasetMeta,
    EventData,
    GroupedData,
    from_cumulative,
    from_failure_times,
    from_grouped,
    from_intervals,
)


def test_interval_and_censoring():
    data = from_intervals([3, 30, 113], censor_time=50, unit="hours")
    np.testing.assert_array_equal(data.times, [3, 33, 146])
    np.testing.assert_array_equal(data.intervals, [3, 30, 113])
    assert data.end_time == 196 and data.n == 3 and data.meta.censored
    assert not from_intervals([1, 2], censor_time=0, unit="hours").meta.censored
    for x in ([-1, 2], [0, 0], [], [float("nan")]):
        with pytest.raises(ValueError):
            from_intervals(x, unit="hours")
    with pytest.raises(ValueError):
        from_intervals([1], censor_time=-1, unit="hours")


def test_immutable_and_no_alias():
    source = np.array([1.0, 2.0])
    data = from_failure_times(source, unit="hours")
    source[0] = 42
    assert data.times[0] == 1
    with pytest.raises(ValueError):
        data.times[0] = 42
    with pytest.raises(ValueError):
        data.times.setflags(write=True)
    with pytest.raises(ValueError):
        data.intervals.setflags(write=True)


@pytest.mark.parametrize("times", [[5, 3, 8], [0, 0], [-1, 2], [[1, 2]], [float("inf")]])
def test_bad_times(times):
    with pytest.raises(ValueError):
        from_failure_times(times, unit="hours")


def test_end_and_metadata():
    assert from_failure_times([1, 3], end_time=4, unit="hours").meta.censored
    with pytest.raises(ValueError):
        from_failure_times([1, 3], end_time=2, unit="hours")
    with pytest.raises(ValueError):
        from_failure_times([1], end_time=float("nan"), unit="hours")
    with pytest.raises(ValueError):
        from_failure_times([1], unit="")
    with pytest.raises(ValueError):
        EventData(np.array([1]), 2, "h", DatasetMeta("x", "y", "z", DataKind.FAILURE_TIMES))
    with pytest.raises(ValueError):
        DatasetMeta("x", "y", "z", "wrong")


def test_grouped_conversions_and_boundaries():
    g = from_cumulative([1, 2, 3], [2, 5, 5], unit="hours")
    np.testing.assert_array_equal(g.edges, [0, 1, 2, 3])
    np.testing.assert_array_equal(g.counts, [2, 3, 0])
    data = from_failure_times([1, 2, 2.5], end_time=3, unit="hours")
    np.testing.assert_array_equal(data.to_grouped([0, 1, 2, 3]).counts, [1, 1, 1])
    with pytest.raises(ValueError):
        data.to_grouped([0, 1, 2])
    with pytest.raises(ValueError):
        from_cumulative([1, 2, 3], [2, 5, 4], unit="hours")
    with pytest.raises(ValueError):
        from_cumulative([1, 2], [1], unit="hours")
    with pytest.raises(ValueError):
        from_cumulative([1, 2], [1, 1.1], unit="hours")


@pytest.mark.parametrize(
    "edges,counts", [([0, 1], [-1]), ([0, 1], [0.5]), ([0, 0], [1]), ([0, 1, 2], [1])]
)
def test_bad_grouped(edges, counts):
    with pytest.raises(ValueError):
        from_grouped(edges, counts, unit="hours")


def test_grouped_is_immutable():
    grouped = from_grouped([0, 1], [2], unit="hours")
    assert isinstance(grouped, GroupedData)
    with pytest.raises(ValueError):
        grouped.counts.setflags(write=True)


def test_zero_intervals_are_preserved_and_logged():
    data = from_intervals([3, 0, 5], unit="hours")
    np.testing.assert_array_equal(data.times, [3, 3, 8])
    np.testing.assert_array_equal(data.intervals, [3, 0, 5])
    assert data.log.entries == [
        {"step": "zero_intervals", "level": "warning", "count": 1, "indices": [2]}
    ]
    initial = from_intervals([0, 2], unit="hours")
    assert initial.log.entries[0]["indices"] == [1]
    np.testing.assert_array_equal(initial.to_grouped([0, 2]).counts, [2])
    with pytest.raises(ValueError):
        initial.to_grouped([-1, 2])
    assert from_failure_times([1, 1, 2], unit="hours").log.entries[0]["indices"] == [2]


def test_missing_unit_rejected():
    for func, args in [
        (from_intervals, ([1],)),
        (from_failure_times, ([1],)),
        (from_grouped, ([0, 1], [1])),
        (from_cumulative, ([1], [1])),
    ]:
        with pytest.raises(TypeError):
            func(*args)


def test_nonnegative_edges():
    with pytest.raises(ValueError):
        from_grouped([-5, 0, 1], [1, 1], unit="hours")
    data = from_failure_times([0, 1, 1, 2], unit="hours")
    assert data.to_grouped([0, 1, 2]).counts.tolist() == [3, 1]


def test_all_constructors_preserve_caller_log():
    from reliabilitylab.data import PreprocessLog

    builders = [
        (from_intervals, ([1, 2],)),
        (from_failure_times, ([1, 2],)),
        (from_grouped, ([0, 1], [2])),
        (from_cumulative, ([1], [2])),
    ]
    for builder, args in builders:
        log = PreprocessLog()
        assert builder(*args, unit="hours", log=log).log is log
