"""Exploratory summaries without transforming the observed failures."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .contracts import EventData, GroupedData
from .io import flag_outliers
from .trend import TrendVerdict, arithmetic_mean, classify_trend, laplace_grouped, laplace_intervals


@dataclass(frozen=True, eq=False)
class EdaReport:
    """Observed sample summary with undefined values represented as None."""

    name: str
    kind: str
    unit: str
    n: int
    censored: bool
    mean: float | None
    median: float | None
    cv: float | None
    outlier_count: int | None
    zero_indices: tuple[int, ...]
    divisible_by_60: float | None
    laplace: NDArray[np.float64]
    running_mean: NDArray[np.float64] | None
    verdict: TrendVerdict


def summarize(data: EventData | GroupedData) -> EdaReport:
    """Summarize event intervals or grouped counts; never infer event times from bins."""
    if isinstance(data, EventData):
        x = data.intervals
        mean = float(np.mean(x))
        u = laplace_intervals(x) if len(x) >= 2 else np.array([])
        return EdaReport(
            data.meta.name,
            "interfailure_times",
            data.unit,
            len(x),
            data.meta.censored,
            mean,
            float(np.median(x)),
            float(np.std(x) / mean) if mean > 0 else None,
            int(np.count_nonzero(flag_outliers(x))),
            tuple((np.flatnonzero(x == 0) + 1).tolist()),
            float(np.mean(np.remainder(x, 60) == 0)),
            u,
            arithmetic_mean(x),
            classify_trend(u, x),
        )
    if isinstance(data, GroupedData):
        u = laplace_grouped(data.counts) if len(data.counts) >= 2 else np.array([])
        return EdaReport(
            data.meta.name,
            "grouped_counts",
            data.unit,
            int(data.counts.sum()),
            data.meta.censored,
            None,
            None,
            None,
            None,
            (),
            None,
            u,
            None,
            classify_trend(u, data.counts, grouped=True),
        )
    raise TypeError("Expected EventData or GroupedData")
