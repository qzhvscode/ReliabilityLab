"""Verify number checking through the usual CLI entry point."""

import json

from typer.testing import CliRunner

from reliabilitylab.cli import app


def test_number_check_directory_reads_table_and_json(tmp_path):
    text = tmp_path / "report.md"
    text.write_text("MAE 是 4.12，覆盖率 96.0%，年份 2026。", encoding="utf-8")
    evidence = tmp_path / "result"
    evidence.mkdir()
    (evidence / "metric.csv").write_text("model,mae\nGO,4.1234\n", encoding="utf-8")
    (evidence / "model.json").write_text('{"coverage": 0.9602}', encoding="utf-8")
    result = CliRunner().invoke(app, ["check-numbers", str(text), "--against", str(evidence)])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["n_matched"] == 2
    assert payload["n_unmatched"] == 1
    assert payload["matches"][0]["source"] == "$.metric.csv[0].mae"
    assert payload["matches"][1]["source"] == "$.model.json.coverage"


def test_number_check_rejects_empty_results_dir(tmp_path):
    text = tmp_path / "report.md"
    text.write_text("测试 30。", encoding="utf-8")
    result = CliRunner().invoke(app, ["check-numbers", str(text), "--against", str(tmp_path)])
    assert result.exit_code == 2
    assert "没有 CSV 或 JSON" in result.output


def test_number_check_experiment_id_reads_existing_detail(tmp_path, monkeypatch):
    import io
    import urllib.request

    def get(url, *, timeout):
        assert url == "http://localhost:8123/experiments/7"
        assert timeout == 10
        return io.BytesIO(b'{"runs": {"GO": {"mae": 33.3456}}}')

    monkeypatch.setattr(urllib.request, "urlopen", get)
    text = tmp_path / "report.md"
    text.write_text("MAE 为 33.35。", encoding="utf-8")
    result = CliRunner().invoke(
        app,
        ["check-numbers", str(text), "--against", "7", "--api-url", "http://localhost:8123"],
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["matches"][0]["source"] == "$.runs.GO.mae"
