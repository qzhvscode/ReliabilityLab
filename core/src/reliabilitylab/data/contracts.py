"""Validated, immutable observations for reliability analysis."""

from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .log import PreprocessLog


class DataKind(StrEnum):
    """The format of observations in the original source."""

    INTERFAILURE_TIMES = "interfailure_times"
    FAILURE_TIMES = "failure_times"
    GROUPED_COUNTS = "grouped_counts"
    CUMULATIVE_COUNTS = "cumulative_counts"


@dataclass(frozen=True)
class DatasetMeta:
    """Source, license, original kind, censoring, and contextual notes."""

    name: str
    source: str
    license: str
    data_kind: DataKind
    censored: bool = False
    notes: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.data_kind, DataKind):
            raise ValueError("data_kind must be a DataKind")
        if not isinstance(self.censored, bool):
            raise ValueError("censored must be a bool")


def _array(values: ArrayLike, name: str) -> NDArray[np.float64]:
    try:
        arr = np.asarray(values, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if arr.ndim != 1 or not len(arr) or not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} must be a nonempty finite one-dimensional array")
    # The immutable bytes buffer prevents re-enabling writes as well as aliasing.
    return np.frombuffer(arr.tobytes(), dtype=np.float64)


def _default_meta(kind: DataKind, censored: bool = False) -> DatasetMeta:
    return DatasetMeta("unnamed", "unspecified", "unspecified", kind, censored)


@dataclass(frozen=True, eq=False)
class EventData:
    """Failure event times and observation end, in the specified unit.

    Use a separate log per independent data object; conversions share that log.
    """

    times: NDArray[np.float64]
    end_time: float
    unit: str
    meta: DatasetMeta
    log: PreprocessLog = field(default_factory=PreprocessLog, compare=False)

    def __post_init__(self) -> None:
        times = _array(self.times, "times")
        if np.any(times < 0) or times[-1] <= 0 or np.any(np.diff(times) < 0):
            raise ValueError("times must be nonnegative, nondecreasing, and end above zero")
        if not np.isfinite(self.end_time) or self.end_time < times[-1]:
            raise ValueError("end_time must be finite and at least the last event time")
        if not isinstance(self.unit, str) or not self.unit.strip():
            raise ValueError("unit must be nonempty")
        if not isinstance(self.meta, DatasetMeta):
            raise ValueError("meta must be DatasetMeta")
        if self.meta.censored != (self.end_time > times[-1]):
            raise ValueError("censored metadata must match observation end time")
        zero_indices = (np.flatnonzero(np.diff(np.r_[0.0, times]) == 0) + 1).tolist()
        if zero_indices:
            self.log.record(
                "zero_intervals", level="warning", count=len(zero_indices), indices=zero_indices
            )
        object.__setattr__(self, "times", times)
        object.__setattr__(self, "end_time", float(self.end_time))

    @property
    def intervals(self) -> NDArray[np.float64]:
        """Return immutable inter-failure times starting at time zero."""
        return _array(np.diff(np.r_[0.0, self.times]), "intervals")

    @property
    def n(self) -> int:
        """Number of observed failures."""
        return len(self.times)

    def to_grouped(self, edges: ArrayLike) -> "GroupedData":
        """Count in [left, right] for the first bin, then (left, right]."""
        e = _array(edges, "edges")
        if len(e) < 2 or np.any(np.diff(e) <= 0) or e[0] != 0 or e[-1] < self.end_time:
            raise ValueError("edges must increase and cover the whole observation window")
        # searchsorted(left) puts a boundary event into the bin ending there.
        bins = np.searchsorted(e, self.times, side="left") - 1
        bins[self.times == e[0]] = 0
        counts = np.bincount(bins, minlength=len(e) - 1)
        grouped = GroupedData(e, counts, self.unit, self.meta, self.log)
        self.log.record("to_grouped", edges=e.tolist())
        return grouped


@dataclass(frozen=True, eq=False)
class GroupedData:
    """Counts in [e0,e1], followed by (edges[i],edges[i+1]]."""

    edges: NDArray[np.float64]
    counts: NDArray[np.int64]
    unit: str
    meta: DatasetMeta
    log: PreprocessLog = field(default_factory=PreprocessLog, compare=False)

    def __post_init__(self) -> None:
        edges = _array(self.edges, "edges")
        counts = _array(self.counts, "counts")
        if edges[0] < 0 or len(edges) != len(counts) + 1 or np.any(np.diff(edges) <= 0):
            raise ValueError("edges must strictly increase and have one more element than counts")
        if np.any(counts < 0) or np.any(counts != np.floor(counts)):
            raise ValueError("counts must be nonnegative integers")
        if np.any(counts >= 2**63):
            raise ValueError("counts exceed int64")
        if not isinstance(self.unit, str) or not self.unit.strip():
            raise ValueError("unit must be nonempty")
        if not isinstance(self.meta, DatasetMeta):
            raise ValueError("meta must be DatasetMeta")
        object.__setattr__(self, "edges", edges)
        object.__setattr__(
            self, "counts", np.frombuffer(counts.astype(np.int64).tobytes(), dtype=np.int64)
        )


def from_intervals(
    intervals: ArrayLike,
    censor_time: float | None = None,
    *,
    unit: str,
    meta: DatasetMeta | None = None,
    log: PreprocessLog | None = None,
) -> EventData:
    """Accumulate nonnegative intervals; censor_time is time after the final event."""
    x = _array(intervals, "intervals")
    if np.any(x < 0):
        raise ValueError("intervals must be nonnegative")
    if censor_time is not None and (not np.isfinite(censor_time) or censor_time < 0):
        raise ValueError("censor_time must be finite and nonnegative")
    times = np.cumsum(x)
    tail = 0.0 if censor_time is None else float(censor_time)
    return EventData(
        times,
        float(times[-1] + tail),
        unit,
        meta or _default_meta(DataKind.INTERFAILURE_TIMES, tail > 0),
        log if log is not None else PreprocessLog(),
    )


def from_failure_times(
    times: ArrayLike,
    end_time: float | None = None,
    *,
    unit: str,
    meta: DatasetMeta | None = None,
    log: PreprocessLog | None = None,
) -> EventData:
    """Validate event times without sorting or altering the source."""
    t = _array(times, "times")
    end = float(t[-1]) if end_time is None else float(end_time)
    return EventData(
        t,
        end,
        unit,
        meta or _default_meta(DataKind.FAILURE_TIMES, bool(end > t[-1])),
        log if log is not None else PreprocessLog(),
    )


def from_grouped(
    edges: ArrayLike,
    counts: ArrayLike,
    *,
    unit: str,
    meta: DatasetMeta | None = None,
    log: PreprocessLog | None = None,
) -> GroupedData:
    """Validate interval boundaries and counts without inventing event times."""
    return GroupedData(
        edges,
        counts,
        unit,
        meta or _default_meta(DataKind.GROUPED_COUNTS),
        log if log is not None else PreprocessLog(),
    )


def from_cumulative(
    times: ArrayLike,
    cum_counts: ArrayLike,
    *,
    unit: str,
    meta: DatasetMeta | None = None,
    log: PreprocessLog | None = None,
) -> GroupedData:
    """Convert cumulative counts to bins [0,t1], (t1,t2], etc."""
    t = _array(times, "times")
    c = _array(cum_counts, "cum_counts")
    if len(t) != len(c) or np.any(t <= 0) or np.any(np.diff(t) <= 0):
        raise ValueError("times must be positive, strictly increasing and match counts")
    if np.any(c < 0) or np.any(c != np.floor(c)) or np.any(np.diff(c) < 0):
        raise ValueError("cumulative counts must be nonnegative integers and nondecreasing")
    return GroupedData(
        np.r_[0.0, t],
        np.diff(np.r_[0.0, c]),
        unit,
        meta or _default_meta(DataKind.CUMULATIVE_COUNTS),
        log if log is not None else PreprocessLog(),
    )
