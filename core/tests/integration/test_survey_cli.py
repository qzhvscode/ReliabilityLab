"""Survey rows reuse the standalone rolling board for the same protocol."""

import csv
import json

from typer.testing import CliRunner

from reliabilitylab.cli import app
from reliabilitylab.report import survey


def test_survey_excludes_grouped_and_matches_the_rolling_cli(tmp_path, monkeypatch):
    monkeypatch.setattr(survey, "list_datasets", lambda: ["ntds", "tohma"])
    monkeypatch.setattr(survey, "MODELS", ("jm", "go", "mo"))
    runner = CliRunner()
    generated = runner.invoke(app, ["survey", "--out", str(tmp_path)])
    assert generated.exit_code == 0, generated.output
    with (tmp_path / "survey.csv").open(encoding="utf-8-sig", newline="") as stream:
        (row,) = list(csv.DictReader(stream))
    assert row["dataset"] == "ntds" and row["generated_at_utc"]
    assert json.loads(row["prediction_statuses"])["JM"]
    output = tmp_path / "board"
    comparison = runner.invoke(
        app,
        [
            "board",
            "rolling",
            "ntds",
            "--models",
            "jm,go,mo",
            "--start",
            row["start"],
            "--refit-every",
            row["refit_every"],
            "--out",
            str(output),
        ],
    )
    assert comparison.exit_code == 0, comparison.output
    with (output / "rolling_comparable.csv").open(encoding="utf-8-sig", newline="") as stream:
        (winner,) = [item for item in csv.DictReader(stream) if item["rank"] == "1"]
    assert (row["best_model"], row["best_mae"]) == (winner["model"], winner["mae"])
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "不能推断因果" in html and "未纳入模型及原因" in html


def test_survey_displays_sys4_tied_leaders(tmp_path, monkeypatch):
    monkeypatch.setattr(survey, "list_datasets", lambda: ["sys4"])
    csv_path, html_path = survey.write_survey(tmp_path)
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        (row,) = list(csv.DictReader(stream))
    assert row["best_model"] == "ISS、GO 并列"
    html = html_path.read_text(encoding="utf-8")
    assert "ISS、GO 并列" in html
    assert "0.1%" in html
