"""Portable experiment snapshots with checksum verification before replay."""

from __future__ import annotations

import hashlib
import io
import json
import math
import platform
from dataclasses import asdict
from importlib import metadata
from pathlib import Path
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

import pandas as pd

from reliabilitylab.data.contracts import EventData, from_failure_times, from_intervals
from reliabilitylab.data.registry import DEFAULT_ROOT
from reliabilitylab.experiment import ExperimentResult, ExperimentSpec, _commit, run_experiment
from reliabilitylab.validation.rolling import CommonBoard, RollingResult, RollingSpec

FILES = ("manifest.json", "data.csv", "expected.json")
TOLERANCE = 1e-9
FORMAT = 1
PACKAGES = (
    "numpy",
    "scipy",
    "statsmodels",
    "matplotlib",
    "pandas",
    "scikit-learn",
    "reliabilitylab",
)


def runtime_versions() -> dict[str, str]:
    """Record the runtime and dependency versions that can affect replay."""
    result = {"python": platform.python_version(), "os": platform.platform()}
    for package in PACKAGES:
        try:
            result[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            result[package] = "未安装"
    return result


def _snapshot(
    result: ExperimentResult,
    runs: dict | None = None,
    board: CommonBoard | None = None,
) -> dict:
    source = result.results if runs is None else runs
    board = result.common if board is None else board
    outcomes = {}
    for name, run in source.items():
        predictions = {}
        for item in run.points:
            forecast = item.forecast
            row = {
                "actual": item.actual,
                "point": forecast.point,
                "median": forecast.median,
                "mean": forecast.mean,
                "status": forecast.status.value,
                "basis": forecast.basis,
                "reason": forecast.reason,
            }
            if isinstance(run, RollingResult):
                row.update(
                    refitted=item.refitted,
                    fit_status=item.fit_status.value,
                    u=item.u,
                    logpdf=item.logpdf,
                    weights=item.weights,
                    members=list(item.members),
                )
            predictions[str(item.index)] = row
        outcomes[name] = {"predictions": predictions, "metrics": asdict(run.metrics)}
    if board is not None:
        for key in ("common", "comparable"):
            for name, values in getattr(board, key).items():
                outcomes[name][key] = asdict(values)
    return outcomes


def write_report_sources(
    directory: Path,
    data: EventData,
    holdout: ExperimentResult,
    rolling: ExperimentResult,
    runs: dict[str, RollingResult],
    board: CommonBoard,
) -> None:
    """Save data actually used and both evaluated scopes from the report run."""
    raw = (DEFAULT_ROOT / holdout.spec.dataset / "data.csv").read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != holdout.dataset_sha256 or digest != rolling.dataset_sha256:
        raise ValueError("原数据哈希已改变，无法导出可复现材料")
    manifest = {
        "format": FORMAT,
        "data_sha256": digest,
        "unit": data.unit,
        "end_time": data.end_time,
        "commit": rolling.git_commit,
        "versions": runtime_versions(),
        "experiments": [
            {"spec": asdict(holdout.spec), "include_ensembles": False, "prequential": False},
            {"spec": asdict(rolling.spec), "include_ensembles": True, "prequential": True},
        ],
    }
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "data.csv").write_bytes(raw)
    (directory / "expected.json").write_text(
        json.dumps([_snapshot(holdout), _snapshot(rolling, runs, board)], allow_nan=False),
        encoding="utf-8",
    )
    (directory / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf-8"
    )


def _read_manifest(files: dict[str, bytes]) -> dict:
    manifest = json.loads(files["manifest.json"])
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
        raise ValueError("不支持的可复现包格式")
    if hashlib.sha256(files["data.csv"]).hexdigest() != manifest.get("data_sha256"):
        raise ValueError("数据 CSV 哈希不符，已拒绝重跑")
    return manifest


def pack_report(directory: Path, out: Path) -> None:
    """Build a zip from the replay sources produced by a report."""
    files = {name: (directory / "replay" / name).read_bytes() for name in FILES}
    _read_manifest(files)
    out.parent.mkdir(parents=True, exist_ok=True)
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    out.write_bytes(buffer.getvalue())


def _data(raw: bytes, manifest: dict) -> EventData:
    table = pd.read_csv(io.BytesIO(raw))
    header = list(table.columns)
    if header not in (["interval"], ["time"]):
        raise ValueError("可复现包数据 CSV 口径无效")
    values = table[header[0]].to_numpy()
    if header == ["time"]:
        return from_failure_times(values, end_time=manifest["end_time"], unit=manifest["unit"])
    event = from_intervals(values, unit=manifest["unit"])
    return from_failure_times(event.times, end_time=manifest["end_time"], unit=event.unit)


def _differences(expected: object, actual: object, key: str, out: list[dict]) -> None:
    if isinstance(expected, dict) and isinstance(actual, dict):
        for field in sorted(expected.keys() | actual.keys()):
            path = f"{key}.{field}"
            if field not in expected or field not in actual:
                out.append(
                    {"path": path, "expected": expected.get(field), "actual": actual.get(field)}
                )
            else:
                _differences(expected[field], actual[field], path, out)
        return
    if isinstance(expected, list) and isinstance(actual, list):
        if len(expected) == len(actual):
            for index, (first, second) in enumerate(zip(expected, actual, strict=True)):
                _differences(first, second, f"{key}[{index}]", out)
            return
    if type(expected) is float and type(actual) is float:
        if math.isclose(expected, actual, rel_tol=TOLERANCE, abs_tol=0):
            return
        out.append(
            {"path": key, "expected": expected, "actual": actual, "difference": actual - expected}
        )
    elif type(expected) is not type(actual) or expected != actual:
        out.append({"path": key, "expected": expected, "actual": actual})


def verify_bundle(path: Path) -> dict:
    """Reject changed data before replay and list every numerical or status difference."""
    from reliabilitylab.ensemble.rolling import combine_all
    from reliabilitylab.validation.rolling import compare_rolling

    try:
        with ZipFile(path) as archive:
            if sorted(archive.namelist()) != sorted(FILES):
                raise ValueError("可复现包成员无效")
            if sum(item.file_size for item in archive.infolist()) > 64 * 1024 * 1024:
                raise ValueError("可复现包数据超出读取容量")
            files = {name: archive.read(name) for name in FILES}
    except BadZipFile as exc:
        raise ValueError("可复现包 ZIP 无效") from exc
    manifest = _read_manifest(files)
    data = _data(files["data.csv"], manifest)
    expected = json.loads(files["expected.json"])
    if not isinstance(expected, list) or len(expected) != len(manifest["experiments"]):
        raise ValueError("实验规格与预期结果的数量不一致")
    if not expected:
        raise ValueError("可复现包没有实验结果")
    compared = []
    differences = []
    for index, (setting, prior) in enumerate(zip(manifest["experiments"], expected, strict=True)):
        raw = dict(setting["spec"])
        raw["models"] = tuple(raw["models"])
        if raw["rolling"] is not None:
            raw["rolling"] = RollingSpec(**raw["rolling"])
        spec = ExperimentSpec(**raw)
        result = run_experiment(
            spec,
            data=data,
            sha256=manifest["data_sha256"],
            record_logpdf=setting["prequential"],
            record_prequential=setting["prequential"],
        )
        if setting["include_ensembles"]:
            runs = {**result.results, **combine_all(result.results)}
            current = _snapshot(result, runs, compare_rolling(runs))
        else:
            current = _snapshot(result)
        _differences(prior, current, f"{spec.mode}[{index}]", differences)
        compared.append({"mode": spec.mode, "models": list(current)})
    versions = runtime_versions()
    changed = {
        key: {"bundle": recorded, "current": versions.get(key)}
        for key, recorded in manifest["versions"].items()
        if versions.get(key) != recorded
    }
    if manifest["commit"] != _commit():
        changed["git_commit"] = {"bundle": manifest["commit"], "current": _commit()}
    return {
        "consistent": not differences,
        "relative_tolerance": TOLERANCE,
        "compared": compared,
        "versions_differ": changed,
        "difference_note": "BP 等模型跨平台数值可能不同，仍逐点比对。",
        "differences": differences,
    }
