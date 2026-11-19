"""`rlab conclude` writes the same numbers as the card and a CSV."""

import csv

from typer.testing import CliRunner

from reliabilitylab.cli import app

runner = CliRunner()


def test_conclude_prints_and_writes_the_card(tmp_path):
    result = runner.invoke(
        app,
        [
            "conclude",
            "ntds",
            "--model",
            "go",
            "--mission",
            "5.5",
            "--bootstrap",
            "20",
            "--out",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "remaining_failures" in result.output
    assert "bootstrap B = 20" in result.output
    with (tmp_path / "conclusion.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    keys = [row["quantity"] for row in rows]
    assert keys[:3] == ["remaining_failures", "current_intensity", "mission_reliability"]
    assert "time_to_target_reliability" in keys
    assert float(rows[0]["value"]) > 0


def test_conclude_rejects_an_unsupported_model():
    result = runner.invoke(app, ["conclude", "ntds", "--model", "arima", "--mission", "5.5"])
    assert result.exit_code != 0
    assert "能力表" in result.output
