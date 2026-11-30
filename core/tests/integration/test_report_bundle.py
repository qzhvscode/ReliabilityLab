"""A report bundle replays both experiments and rejects modified input before fitting."""

import json
from zipfile import ZipFile

from typer.testing import CliRunner

from reliabilitylab.cli import app
from reliabilitylab.report import bundle


def test_report_bundle_roundtrip_and_tamper(tmp_path, monkeypatch):
    cli = CliRunner()
    output = cli.invoke(
        app,
        ["run", "--dataset", "ntds", "--models", "jm,go", "--out", str(tmp_path), "--bundle-ready"],
    )
    assert output.exit_code == 0, output.output
    archive = tmp_path / "report.zip"
    exported = cli.invoke(
        app, ["bundle", "export", "--report-dir", str(tmp_path), "--out", str(archive)]
    )
    assert exported.exit_code == 0, exported.output
    verified = cli.invoke(app, ["bundle", "verify", str(archive)])
    assert verified.exit_code == 0, verified.output
    result = json.loads(verified.output)
    assert result["consistent"] and result["differences"] == []
    assert [entry["mode"] for entry in result["compared"]] == ["holdout", "rolling"]
    assert "ENS-PLR" in result["compared"][1]["models"]

    with ZipFile(archive) as original:
        files = {name: original.read(name) for name in original.namelist()}
    different_version = tmp_path / "different-versions.zip"
    manifest = json.loads(files["manifest.json"])
    manifest["versions"]["python"] = "older Python"
    with ZipFile(different_version, "w") as versioned:
        for name, raw in files.items():
            versioned.writestr(name, json.dumps(manifest) if name == "manifest.json" else raw)
    replayed = cli.invoke(app, ["bundle", "verify", str(different_version)])
    assert replayed.exit_code == 0, replayed.output
    changed = json.loads(replayed.output)
    assert changed["consistent"] and changed["compared"] == result["compared"]
    assert changed["versions_differ"]["python"]["bundle"] == "older Python"

    lines = files["data.csv"].splitlines(keepends=True)
    lines[1] = b"999\n"
    files["data.csv"] = b"".join(lines)
    tampered = tmp_path / "different.zip"
    with ZipFile(tampered, "w") as updated:
        for name, raw in files.items():
            updated.writestr(name, raw)

    def forbidden(*args, **kwargs):
        raise AssertionError("running a model after hash failure")

    monkeypatch.setattr(bundle, "run_experiment", forbidden)
    checked = cli.invoke(app, ["bundle", "verify", str(tampered)])
    assert checked.exit_code == 2, checked.output
    assert "哈希不符" in checked.output


def test_difference_lists_relative_value_and_status_changes():
    previous = {"BP": {"predictions": {"1": {"point": 2.0, "status": "ok"}}}}
    replay = {"BP": {"predictions": {"1": {"point": 2.1, "status": "failed"}}}}
    found = []
    bundle._differences(previous, replay, "rolling", found)
    assert [item["path"] for item in found] == [
        "rolling.BP.predictions.1.point",
        "rolling.BP.predictions.1.status",
    ]
    assert found[0]["difference"] == 2.1 - 2.0
    found.clear()
    bundle._differences(2.0, 2.0 + 1e-10, "point", found)
    assert found == []


def test_unknown_bundle_format_is_rejected_before_loading_data(tmp_path, monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("invalid manifest must stop before loading observations")

    monkeypatch.setattr(bundle, "_data", forbidden)
    archive = tmp_path / "future.zip"
    with ZipFile(archive, "w") as zipped:
        zipped.writestr("manifest.json", json.dumps({"format_version": 2}))
        zipped.writestr("data.csv", "time\n1\n")
        zipped.writestr("expected.json", "[]")
    result = CliRunner().invoke(app, ["bundle", "verify", str(archive)])
    assert result.exit_code == 2
    assert "format_version" in result.output
