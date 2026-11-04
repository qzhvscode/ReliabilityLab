"""CLI, scoring and plot integration tests for the course board."""

import csv
from dataclasses import replace

import pytest
from typer.testing import CliRunner

from reliabilitylab.cli import app
from reliabilitylab.data.contracts import from_intervals
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.models.base import PredStatus
from reliabilitylab.models.jm import JM
from reliabilitylab.models.mo import MO
from reliabilitylab.solvers import default_fit_config
from reliabilitylab.validation.holdout import HoldoutSpec, run_holdout

runner = CliRunner()


def test_textbook():
    result = runner.invoke(app, ["board", "textbook"])
    assert result.exit_code == 0, result.output
    assert "leakage=True" in result.output and "2.438839" in result.output


@pytest.mark.parametrize("mode", ["conditional", "multistep"])
def test_course_cli(mode, tmp_path):
    result = runner.invoke(
        app,
        [
            "board",
            "course",
            "ntds",
            "--n-train",
            "26",
            "--n-test",
            "5",
            "--mode",
            mode,
            "--out",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    with (tmp_path / "predictions.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 20  # JM、GO、MO、ISS 各 5 个测试点
    assert {r["basis"] for r in rows} == (
        {"conditional_median"} if mode == "conditional" else {"expected_path"}
    )
    jm = rows[0]
    assert float(jm["predicted"]) == pytest.approx(
        float(jm["median"] if mode == "conditional" else jm["mean"])
    )
    assert (tmp_path / "cumulative.png").stat().st_size > 0
    assert (tmp_path / "intervals.png").stat().st_size > 0


def test_frozen_multistep_and_conditional_history():
    data = load_dataset("ntds")
    changed = from_intervals([*data.intervals[:26], *([1000] * 8)], unit=data.unit)
    cfg = default_fit_config()
    for mode in ("conditional", "multistep"):
        a = run_holdout(JM(), data, HoldoutSpec(26, 5, mode), cfg)
        b = run_holdout(JM(), changed, HoldoutSpec(26, 5, mode), cfg)
        assert [p.predicted for p in a.points] == [p.predicted for p in b.points]
    with pytest.raises(ValueError):
        run_holdout(JM(), data, HoldoutSpec(26, 100), cfg)


def test_mo_overflow_is_failed():
    data = load_dataset("ntds")
    model = MO()
    model.fit(data, default_fit_config())
    model.fit_result = replace(model.fit_result, params={"lambda0": 1.0, "theta": 1000.0})
    point = model.predict(1)[0]
    assert point.status is PredStatus.FAILED
    assert point.reason and point.basis == "expected_path"


def test_plot_uses_exported_predictions(tmp_path, monkeypatch):
    from matplotlib.axes import Axes

    seen = {}
    original = Axes.plot

    def capture(self, *args, **kwargs):
        label = kwargs.get("label", "")
        if "RMSE=" in label:
            seen[label.split()[0]] = list(args[1])
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Axes, "plot", capture)
    result = runner.invoke(
        app,
        [
            "board",
            "course",
            "ntds",
            "--n-train",
            "26",
            "--n-test",
            "5",
            "--mode",
            "multistep",
            "--out",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    with (tmp_path / "predictions.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for model in ("JM", "GO", "MO"):
        assert seen[model] == pytest.approx(
            [float(row["predicted"]) for row in rows if row["model"] == model]
        )
