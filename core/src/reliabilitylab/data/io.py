"""Conservative data-format inference, table reading, and operation logs."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike, NDArray

from .contracts import DataKind, _array

Confidence = Literal["low", "medium", "high"]


def infer_kind(values: ArrayLike) -> tuple[DataKind, Confidence, list[str]]:
    """Suggest a kind with reasons; the caller must confirm ambiguous results.

    Monotone positive values may also be intervals; integer sequences may be counts.
    No inference can recover source semantics from values alone.
    """
    x = _array(values, "values")
    integer = bool(np.all((x >= 0) & (x == np.floor(x))))
    positive = bool(np.all(x > 0))
    increasing = len(x) > 1 and bool(np.all(np.diff(x) > 0))
    if not positive:
        if integer:
            return (
                DataKind.GROUPED_COUNTS,
                "low",
                ["Nonnegative integers may be grouped or cumulative counts; confirm source."],
            )
        raise ValueError("values must be positive times or nonnegative integer counts")
    if increasing:
        return (
            DataKind.FAILURE_TIMES,
            "low",
            [
                "Strictly increasing values could be failure times or intervals."
                + (" Integer values could also be counts." if integer else "")
            ],
        )
    return (
        DataKind.INTERFAILURE_TIMES,
        "low" if integer else "medium",
        [
            "Nonmonotone positive values suggest intervals."
            + (" Integer values could also be grouped counts." if integer else "")
        ],
    )


@dataclass
class PreprocessLog:
    """Append-only record of read and preprocessing operations."""

    entries: list[dict[str, Any]] = field(default_factory=list)

    def record(self, step: str, **details: Any) -> None:
        """Append a named operation and JSON-serializable details."""
        if not step.strip():
            raise ValueError("step must be nonempty")
        self.entries.append({"step": step, **details})

    def to_json(self, path: str | Path | None = None) -> str:
        """Return JSON and optionally write it as UTF-8 to path."""
        result = json.dumps(self.entries, ensure_ascii=False, indent=2, allow_nan=False)
        if path is not None:
            Path(path).write_text(result, encoding="utf-8")
        return result


@dataclass(frozen=True, eq=False)
class LoadedTable:
    """Raw numeric column with its suggested or explicitly supplied kind."""

    values: NDArray[np.float64]
    kind: DataKind
    confidence: Confidence
    reasons: tuple[str, ...]
    log: PreprocessLog


def load_table(
    path: str | Path, kind: DataKind | None = None, column: str | int | None = None
) -> LoadedTable:
    """Read a CSV/XLSX numeric column; require explicit column for multi-column input.

    A header is required. Invalid/missing cells cause ValueError rather than removal.
    Auto-detection is only a suggestion and is exposed with confidence and reasons.
    """
    source = Path(path)
    suffix = source.suffix.lower()
    if suffix == ".csv":
        table = pd.read_csv(source)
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
    values = _array(pd.to_numeric(col, errors="raise").to_numpy(), "values")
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
    if np.any(x <= 0):
        raise ValueError("intervals must be positive")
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
