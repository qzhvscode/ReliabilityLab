"""Test dataset screening and plotting without network or data mutation."""

import csv
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reliabilitylab.cli import app
from reliabilitylab.data.eda import summarize
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.viz.eda_plots import plot_eda

runner = CliRunner()


def test_screen_includes_precision_and_33_datasets(tmp_path):
    out = tmp_path / "screen.csv"
    result = runner.invoke(app, ["data", "screen", "--out", str(out)])
    assert result.exit_code == 0, result.output
    with out.open(encoding="utf-8-sig", newline="") as f:
        rows = {row["名称"]: row for row in csv.DictReader(f)}
    assert len(rows) == 33
    assert float(rows["sys1"]["记录精度"]) == pytest.approx(9 / 136)
    assert rows["sys1g"]["记录精度"] == ""
    assert rows["sys1g"]["峰值位置k"] == "83"
    assert float(rows["sys1g"]["峰后u"]) == pytest.approx(-1.9639610121)
    assert rows["sys1"]["n"] == "136"


def test_sys1_figures(tmp_path):
    data = load_dataset("sys1")
    try:
        paths = plot_eda(data, summarize(data), tmp_path)
    except RuntimeError as exc:
        if "缺少中文字体" in str(exc):
            pytest.skip("CJK fonts unavailable on test host")
        raise
    assert len(paths) == 4
    assert all(Path(path).read_bytes().startswith(b"\x89PNG") for path in paths)
    result = runner.invoke(app, ["data", "inspect", "sys1", "--out", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert "33, 61, 104" in result.output
