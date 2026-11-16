"""Conservative data-format inference, table reading, and operation logs."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike, NDArray

from .contracts import DataKind, _array
from .log import PreprocessLog

Confidence = Literal["low", "medium", "high"]


def infer_kind(values: ArrayLike) -> tuple[DataKind, Confidence, list[str]]:
    """Suggest a kind with reasons; the caller must confirm ambiguous results.

    Monotone positive values may also be intervals; integer sequences may be counts.
    No inference can recover source semantics from values alone.
    """
    x = _array(values, "values")
    integer = bool(np.all((x >= 0) & (x == np.floor(x))))
    nonnegative = bool(np.all(x >= 0))
    increasing = len(x) > 1 and nonnegative and bool(np.all(np.diff(x) >= 0))
    if not nonnegative:
        raise ValueError("values must be nonnegative")
    if increasing:
        return (
            DataKind.FAILURE_TIMES,
            "low" if integer or np.any(np.diff(x) == 0) else "medium",
            ["Nondecreasing values may be event times, intervals or counts; confirm source."],
        )
    if integer and np.any(x == 0):
        return (
            DataKind.GROUPED_COUNTS,
            "low",
            [
                "Integer sequences with zero may also be failure intervals "
                "recorded in integer time units; confirm source."
            ],
        )
    return (
        DataKind.INTERFAILURE_TIMES,
        "low" if integer or np.any(x == 0) else "medium",
        ["Nonmonotone values suggest intervals; confirm source."],
    )


@dataclass(frozen=True, eq=False)
class LoadedTable:
    """Raw numeric column with its suggested or explicitly supplied kind."""

    values: NDArray[np.float64]
    kind: DataKind
    confidence: Confidence
    reasons: tuple[str, ...]
    log: PreprocessLog


def _first_row_is_numeric(source: Path) -> bool:
    """Whether the first CSV row can be parsed as numbers (then it is data)."""
    probe = pd.read_csv(source, header=None, nrows=1)
    if probe.empty:
        raise ValueError("table is empty")
    for value in probe.iloc[0]:
        try:
            float(str(value))
        except (TypeError, ValueError):
            return False
    return True


def load_table(
    path: str | Path,
    kind: DataKind | None = None,
    column: str | int | None = None,
    *,
    header: bool | None = None,
) -> LoadedTable:
    """Read a CSV/XLSX numeric column; require explicit column for multi-column input.

    ``header=None`` (default) treats a non-numeric first CSV row as the header and a
    fully numeric one as data; ``True``/``False`` forces the decision. Invalid or
    missing cells cause ValueError rather than removal. Auto-detection is only a
    suggestion and is exposed with confidence and reasons.
    """
    source = Path(path)
    suffix = source.suffix.lower()
    if suffix == ".csv":
        use_header = header
        if use_header is None:
            use_header = not _first_row_is_numeric(source)
        try:
            table = pd.read_csv(source, header=0 if use_header else None)
        except pd.errors.EmptyDataError as exc:
            raise ValueError("table is empty") from exc
    elif suffix == ".xlsx":
        table = pd.read_excel(source)
    else:
        raise ValueError("only CSV and XLSX are supported")
    if table.empty:
        raise ValueError("table is empty")
    if column is None:
        if len(table.columns) != 1:
            raise ValueError("column is required for a multi-column table")
        col = table.iloc[:, 0]
    elif isinstance(column, int):
        if column < 0 or column >= len(table.columns):
            raise ValueError("column index is out of range")
        col = table.iloc[:, column]
    else:
        if column not in table.columns:
            raise ValueError("column not found")
        col = table[column]
    try:
        numeric = pd.to_numeric(col, errors="raise").to_numpy()
    except (TypeError, ValueError) as exc:
        raise ValueError(f"values must be numeric: {exc}") from exc
    values = _array(numeric, "values")
    if kind is not None and not isinstance(kind, DataKind):
        raise ValueError("kind must be a DataKind")
    selected, confidence, reasons = (
        infer_kind(values)
        if kind is None
        else (kind, "high", ["Kind supplied by caller; not inferred."])
    )
    log = PreprocessLog()
    log.record("read", path=str(source), column=str(col.name), rows=len(values))
    log.record("kind", kind=selected.value, confidence=confidence, reasons=reasons)
    return LoadedTable(values, selected, confidence, tuple(reasons), log)


def flag_outliers(intervals: ArrayLike, method: Literal["iqr", "mad"] = "iqr") -> NDArray[np.bool_]:
    """Flag outliers using 1.5 IQR or 3.5 modified MAD; never modify inputs.

    With zero IQR/MAD, values different from the median are marked when present.
    """
    x = _array(intervals, "intervals")
    if np.any(x < 0):
        raise ValueError("intervals must be nonnegative")
    if method == "iqr":
        q1, q3 = np.percentile(x, [25, 75])
        spread = q3 - q1
        return np.asarray((x < q1 - 1.5 * spread) | (x > q3 + 1.5 * spread), dtype=bool)
    if method == "mad":
        median = np.median(x)
        deviation = np.abs(x - median)
        mad = np.median(deviation)
        return np.asarray(
            deviation > 0 if mad == 0 else 0.67448975 * deviation / mad > 3.5, dtype=bool
        )
    raise ValueError("method must be iqr or mad")
