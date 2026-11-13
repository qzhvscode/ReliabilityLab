"""Load versioned, checksum-verified Rsrat datasets from the project directory."""

import hashlib
import io
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from .contracts import (
    DataKind,
    DatasetMeta,
    EventData,
    GroupedData,
    from_failure_times,
    from_grouped,
    from_intervals,
)
from .log import PreprocessLog

DEFAULT_ROOT = Path(__file__).resolve().parents[4] / "datasets" / "processed"


def list_datasets(root: str | Path | None = None) -> list[str]:
    """Return sorted dataset names with both data.csv and metadata.yaml present."""
    base = Path(root) if root is not None else DEFAULT_ROOT
    if not base.is_dir():
        raise FileNotFoundError(f"Dataset directory not found: {base}")
    return sorted(
        p.name
        for p in base.iterdir()
        if p.is_dir() and (p / "data.csv").is_file() and (p / "metadata.yaml").is_file()
    )


def dataset_sha256(name: str, root: str | Path | None = None) -> str:
    """Return the SHA-256 recorded in the registry metadata for ``name``.

    ``load_dataset`` verifies that the CSV bytes hash to this value. Experiment
    results record it so persistence can detect a stale database import instead
    of silently pairing an experiment with the wrong data version.
    """
    base = Path(root) if root is not None else DEFAULT_ROOT
    if name not in list_datasets(base):
        raise ValueError(f"Unknown dataset: {name}")
    info = yaml.safe_load((base / name / "metadata.yaml").read_text(encoding="utf-8"))
    if not isinstance(info, dict) or info.get("name") != name:
        raise ValueError("Invalid dataset metadata")
    sha256 = info.get("sha256")
    if (
        not isinstance(sha256, str)
        or len(sha256) != 64
        or any(char not in "0123456789abcdef" for char in sha256)
    ):
        raise ValueError(f"Invalid dataset checksum in metadata: {name}")
    return sha256


def load_dataset(name: str, root: str | Path | None = None) -> EventData | GroupedData:
    """Load a known dataset and preserve its observations and right-censoring.

    Reject unknown names, modified CSV bytes, inconsistent counts or malformed
    metadata. The optional root allows external data without hardcoded paths.
    """
    base = Path(root) if root is not None else DEFAULT_ROOT
    if name not in list_datasets(base):
        raise ValueError(f"Unknown dataset: {name}")
    directory = base / name
    info = yaml.safe_load((directory / "metadata.yaml").read_text(encoding="utf-8"))
    if not isinstance(info, dict) or info.get("name") != name:
        raise ValueError("Invalid dataset metadata")
    raw = (directory / "data.csv").read_bytes()
    if hashlib.sha256(raw).hexdigest() != info.get("sha256"):
        raise ValueError(f"Dataset checksum mismatch: {name}")
    try:
        kind = DataKind(info["data_kind"])
        unit = info["unit"]
        source = info["source_url"]
        license_name = info["license"]
        count = info["n_failures"]
        censor = info["censor_time"]
    except (KeyError, ValueError) as exc:
        raise ValueError("Missing or invalid dataset metadata") from exc
    table = pd.read_csv(io.BytesIO(raw))
    log = PreprocessLog()
    log.record("read", path=str(directory / "data.csv"), rows=len(table))
    log.record("kind", kind=kind.value, source="metadata")
    meta = DatasetMeta(
        name=name,
        source=source,
        license=license_name,
        data_kind=kind,
        censored=censor is not None and censor > 0,
        notes=info.get("notes", ""),
    )
    if kind is DataKind.INTERFAILURE_TIMES:
        if list(table.columns) != ["interval"]:
            raise ValueError("Expected interval column")
        values = table["interval"].to_numpy()
        result = from_intervals(values, censor_time=censor, unit=unit, meta=meta, log=log)
        zero_indices = (np.flatnonzero(values == 0) + 1).tolist()
        if (
            result.n != count
            or info.get("n_zero_intervals") != len(zero_indices)
            or info.get("zero_interval_indices") != zero_indices
        ):
            raise ValueError("Interval metadata does not match CSV")
        return result
    if kind is DataKind.FAILURE_TIMES:
        if list(table.columns) != ["time"]:
            raise ValueError("Expected time column")
        result = from_failure_times(table["time"].to_numpy(), unit=unit, meta=meta, log=log)
        if result.n != count:
            raise ValueError("Failure-time metadata does not match CSV")
        return result
    if kind is DataKind.GROUPED_COUNTS:
        if list(table.columns) != ["count"] or censor is not None:
            raise ValueError("Expected uncensored count column")
        counts = table["count"].to_numpy()
        result = from_grouped(np.arange(len(counts) + 1), counts, unit=unit, meta=meta, log=log)
        if int(result.counts.sum()) != count:
            raise ValueError("Grouped count metadata does not match CSV")
        return result
    raise ValueError("Dataset kind is not supported by registry")
