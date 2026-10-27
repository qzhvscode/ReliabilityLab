"""Extract the pinned Rsrat dacs datasets without changing observations."""

from __future__ import annotations

import argparse
import hashlib
import tempfile
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import pyreadr
import yaml

COMMIT = "443e37ab0f99a7eb2c30138758c6675147a26de4"
URL = f"https://raw.githubusercontent.com/SwReliab/Rsrat/{COMMIT}/data/dacs.rda"
SOURCE_SHA256 = "f9891a48cbdf0776d97512d8bc4da17ff6f4811dd2434cab76b176656ac85ad7"
SYSTEMS = (
    "sys1",
    "sys2",
    "sys3",
    "sys4",
    "sys5",
    "sys6",
    "sys14c",
    "sys17",
    "sys27",
    "sys40",
    "ss1a",
    "ss1b",
    "ss1c",
    "ss2",
    "ss3",
    "ss4",
)
EXPECTED = set(SYSTEMS) | {name + "g" for name in SYSTEMS} | {"tohma"}
ROOT = Path(__file__).resolve().parents[2]


def extract(raw: bytes, output: Path) -> dict[str, dict]:
    """Verify source and write deterministic CSV and metadata for each object."""
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError("dacs.rda checksum mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "dacs.rda"
        source.write_bytes(raw)
        objects = pyreadr.read_r(str(source))
    if set(objects) != EXPECTED:
        raise ValueError("source object names differ from expected manifest")
    metadata = {}
    for name in sorted(objects):
        frame = objects[name]
        values = frame.to_numpy().flatten()
        if (
            frame.shape[1] != 1
            or not np.all(np.isfinite(values))
            or np.any(values != np.floor(values))
        ):
            raise ValueError(f"unexpected shape or noninteger values: {name}")
        values = values.astype(np.int64)
        grouped = name.endswith("g") or name == "tohma"
        if grouped:
            if np.any(values < 0):
                raise ValueError(f"negative grouped count: {name}")
            data = values
            censor = None
            count = int(values.sum())
            unit = "tests" if name == "tohma" else "working_days"
            note = (
                "Grouping boundaries assumed [0,1], then (k-1,k]; one source observation per test."
                if name == "tohma"
                else "Grouping boundaries assumed [0,1], then (k-1,k]; one source observation per working day."
            )
            if name == "tohma":
                note += " 候选原始文献与计数口径待核实。"
            zero_positions = None
            header = "count"
        else:
            if values[-1] >= 0 or np.any(values[:-1] < 0):
                raise ValueError(f"unexpected right-censor encoding: {name}")
            data = values[:-1]
            censor = int(-values[-1])
            count = len(data)
            unit = "cpu_seconds"
            zero_positions = (np.flatnonzero(data == 0) + 1).tolist()
            note = (
                "CPU time 依据 Rsrat 文档；单位'秒'依据量级推断，"
                "原始出处（Musa 1979 / Musa 1987）待核实。"
                f"零间隔位置（从 1 开始）：{zero_positions}。"
            )
            header = "interval"
        # The source contains integral values; write integers to preserve them exactly.
        csv = header + "\n" + "".join(f"{int(value)}\n" for value in data)
        csv_bytes = csv.encode("utf-8")
        info = {
            "name": name,
            "source_url": URL,
            "source_commit": COMMIT,
            "source_sha256": SOURCE_SHA256,
            "license": "Rsrat package MIT; underlying data rights not separately established",
            "original_collector": "Yoshihiro Tohma" if name == "tohma" else "John Musa",
            "citation": (
                "Tohma, Y. et al. (原始文献待核实); as distributed in Okamura, Rsrat 1.6.4"
                if name == "tohma"
                else "Musa, J. D. (1979), Software Reliability Data, Bell Telephone Laboratories / DACS; Okamura, Rsrat 1.6.4"
            ),
            "data_kind": "grouped_counts" if grouped else "interfailure_times",
            "unit": unit,
            "n_failures": count,
            "censor_time": censor,
            "n_zero_intervals": len(zero_positions)
            if zero_positions is not None
            else None,
            "zero_interval_indices": zero_positions,
            "sha256": hashlib.sha256(csv_bytes).hexdigest(),
            "notes": note,
        }
        dest = output / name
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "data.csv").write_bytes(csv_bytes)
        serialized = yaml.safe_dump(
            info, allow_unicode=True, sort_keys=False, width=1000
        )
        (dest / "metadata.yaml").write_bytes(serialized.encode("utf-8"))
        metadata[name] = info
    return metadata


def main() -> None:
    """Read an optional local source or download the pinned object and extract."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="already downloaded dacs.rda")
    parser.add_argument("--out", type=Path, default=ROOT / "datasets" / "processed")
    args = parser.parse_args()
    if args.input:
        raw = args.input.read_bytes()
    else:
        with urlopen(URL, timeout=30) as response:
            raw = response.read()
    result = extract(raw, args.out)
    print(f"Extracted {len(result)} datasets to {args.out}")


if __name__ == "__main__":
    main()
