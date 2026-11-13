"""Integration checks against pinned extracted source data."""

import hashlib
import shutil
from pathlib import Path

import numpy as np
import pytest
import yaml

from reliabilitylab.data.registry import dataset_sha256, list_datasets, load_dataset

ROOT = Path(__file__).resolve().parents[3] / "datasets" / "processed"


def test_registry_dataset_counts_and_right_censoring():
    assert len(list_datasets(ROOT)) == 35  # 33 组 Rsrat 数据 + NTDS + hydraulic45
    for name, n in {"sys1": 136, "sys2": 54, "sys3": 38, "sys17": 38, "sys40": 101}.items():
        data = load_dataset(name, ROOT)
        assert data.n == n
        info = yaml.safe_load((ROOT / name / "metadata.yaml").read_text(encoding="utf8"))
        assert data.end_time == pytest.approx(data.times[-1] + info["censor_time"])
    data = load_dataset("sys1", ROOT)
    meta = yaml.safe_load((ROOT / "sys1" / "metadata.yaml").read_text(encoding="utf8"))
    assert meta["n_zero_intervals"] == 3
    assert meta["zero_interval_indices"] == [33, 61, 104]
    assert (np.flatnonzero(data.intervals == 0) + 1).tolist() == [33, 61, 104]
    assert [entry["step"] for entry in data.log.entries] == ["read", "kind", "zero_intervals"]
    assert data.log.entries[-1]["indices"] == [33, 61, 104]
    assert data.unit == "cpu_seconds"
    assert int(load_dataset("sys1g", ROOT).counts.sum()) == 136
    assert load_dataset("sys1g", ROOT).unit == "working_days"
    assert load_dataset("tohma", ROOT).unit == "tests"


def test_all_sets_load_and_hashes_match():
    for name in list_datasets(ROOT):
        data = load_dataset(name, ROOT)
        raw = (ROOT / name / "data.csv").read_bytes()
        info = yaml.safe_load((ROOT / name / "metadata.yaml").read_text(encoding="utf8"))
        assert hashlib.sha256(raw).hexdigest() == info["sha256"]
        assert data.unit == info["unit"]


def test_dataset_sha256_comes_from_metadata_and_rejects_bad_metadata(tmp_path):
    """M1: registry checksum is the version tag recorded on experiment results."""
    for name in list_datasets(ROOT):
        info = yaml.safe_load((ROOT / name / "metadata.yaml").read_text(encoding="utf8"))
        raw = (ROOT / name / "data.csv").read_bytes()
        assert dataset_sha256(name, ROOT) == info["sha256"]
        assert hashlib.sha256(raw).hexdigest() == dataset_sha256(name, ROOT)

    with pytest.raises(ValueError, match="Unknown dataset"):
        dataset_sha256("missing", ROOT)

    shutil.copytree(ROOT / "sys1", tmp_path / "sys1")
    info_path = tmp_path / "sys1" / "metadata.yaml"
    info = yaml.safe_load(info_path.read_text(encoding="utf8"))
    info["sha256"] = "not-a-sha256"
    info_path.write_text(yaml.safe_dump(info, allow_unicode=True), encoding="utf8")
    with pytest.raises(ValueError, match="Invalid dataset checksum"):
        dataset_sha256("sys1", tmp_path)


def test_detects_tampering_and_unknown_name(tmp_path):
    shutil.copytree(ROOT / "sys1", tmp_path / "sys1")
    with pytest.raises(ValueError, match="Unknown dataset"):
        load_dataset("../sys1", tmp_path)
    with (tmp_path / "sys1" / "data.csv").open("a", encoding="utf8") as handle:
        handle.write("999\n")
    with pytest.raises(ValueError, match="checksum"):
        load_dataset("sys1", tmp_path)


def test_units_and_provenance():
    expected = (
        "CPU time 依据 Rsrat 文档；单位'秒'依据量级推断，原始出处（Musa 1979 / Musa 1987）待核实。"
    )
    for name in list_datasets(ROOT):
        info = yaml.safe_load((ROOT / name / "metadata.yaml").read_text(encoding="utf8"))
        if name == "ntds":
            assert info["unit"] == "days"
            assert load_dataset(name, ROOT).intervals[27] == 47
        elif name == "hydraulic45":
            assert info["unit"] == "unknown"
            data = load_dataset(name, ROOT)
            assert data.n == 45 and data.times[-1] == 3982
        elif info["data_kind"] == "interfailure_times":
            assert info["unit"] == "cpu_seconds"
            assert expected in info["notes"]
        elif name == "tohma":
            assert info["unit"] == "tests"
        else:
            assert info["unit"] == "working_days"


def test_tohma_citation_is_distinct_from_musa():
    info = yaml.safe_load((ROOT / "tohma" / "metadata.yaml").read_text(encoding="utf8"))
    assert (
        info["citation"]
        == "Tohma, Y. et al. (原始文献待核实); as distributed in Okamura, Rsrat 1.6.4"
    )
    assert "Musa" not in info["citation"]
    assert "候选原始文献与计数口径待核实" in info["notes"]
    assert info["unit"] == "tests"
