"""The survey endpoint serves the CLI snapshot without touching the database."""

from fastapi.testclient import TestClient
from reliabilitylab.cli import app
from reliabilitylab.report import survey
from typer.testing import CliRunner

from reliabilitylab_api.main import create_app


def test_survey_reads_cli_output(tmp_path, monkeypatch):
    monkeypatch.setenv("RLAB_SURVEY_DIR", str(tmp_path))
    monkeypatch.setattr(survey, "list_datasets", lambda: ["ntds", "tohma"])
    cli = CliRunner().invoke(app, ["survey"])
    assert cli.exit_code == 0, cli.output
    assert (tmp_path / "index.html").is_file()

    def unexpected_fit(*_args, **_kwargs):
        raise AssertionError("GET /survey must never start an experiment")

    monkeypatch.setattr(survey, "run_experiment", unexpected_fit)
    with TestClient(create_app()) as client:
        response = client.get("/survey")

    assert response.status_code == 200
    body = response.json()
    assert body["generated_at_utc"]
    assert body["models"] == ["JM", "GO", "MO", "ISS", "ARIMA", "GM11"]
    assert body["omitted"] == [
        {"model": model, "reason": reason} for model, reason in survey.OMITTED.items()
    ]
    assert body["start_rule"] == survey.START_RULE
    assert body["refit_every"] == survey.REFIT_EVERY
    assert body["note"] == survey.NOTE
    (row,) = body["rows"]
    assert row["dataset"] == "ntds" and row["start"] == 20
    assert row["prediction_statuses"]["JM"]


def test_survey_reports_missing_and_corrupted_csv(tmp_path, monkeypatch):
    monkeypatch.setenv("RLAB_SURVEY_DIR", str(tmp_path))
    with TestClient(create_app()) as client:
        missing = client.get("/survey")
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "survey_not_found"

        (tmp_path / "survey.csv").write_text("dataset,wrong_header\nntds,1\n")
        corrupt = client.get("/survey")
        assert corrupt.status_code == 500
        assert corrupt.json()["error"]["code"] == "invalid_survey"
