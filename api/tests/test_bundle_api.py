"""Database and browser downloads replay exactly the stored experiment."""

import json
from io import BytesIO
from zipfile import ZipFile

import pytest
from reliabilitylab.cli import app
from reliabilitylab.report.bundle import verify_bundle
from typer.testing import CliRunner

from reliabilitylab_api import bundle_hook


@pytest.mark.parametrize("mode", ["holdout", "rolling"])
def test_stored_bundle_roundtrip(client_with_data, engine, tmp_path, monkeypatch, mode):
    from sqlalchemy.orm import Session

    client = client_with_data
    payload = {"dataset": "ntds", "models": ["go", "jm"], "mode": mode}
    payload.update(
        {"n_train": 26, "n_test": 5}
        if mode == "holdout"
        else {"rolling": {"start": 26}}
    )
    row = client.post("/experiments", json=payload)
    assert row.status_code == 201, row.text
    key = row.json()["id"]
    response = client.get(f"/experiments/{key}/bundle")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/zip"
    assert (
        response.headers["content-disposition"]
        == f'attachment; filename="experiment-{key}-bundle.zip"'
    )
    file = tmp_path / "saved.zip"
    file.write_bytes(response.content)
    checked = verify_bundle(file)
    assert checked["consistent"], checked["differences"]
    with ZipFile(BytesIO(response.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert (
            manifest["format_version"] == 1
            and manifest["data_encoding"] == "original_csv"
        )

    def export(experiment_id):
        with Session(engine) as session:
            return bundle_hook.export_saved_bundle(session, experiment_id)

    monkeypatch.setattr(bundle_hook, "export_configured_bundle", export)
    result = CliRunner().invoke(
        app, ["bundle", "export", "--experiment", str(key), "--out", str(file)]
    )
    assert result.exit_code == 0, result.output
    assert verify_bundle(file)["consistent"]


def test_bundle_refuses_unknown_or_changed_dataset(client_with_data, engine):
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from reliabilitylab_api.models import Dataset

    client = client_with_data
    missing = client.get("/experiments/99999/bundle")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "unknown_experiment"
    row = client.post(
        "/experiments",
        json={
            "dataset": "ntds",
            "models": ["go"],
            "mode": "holdout",
            "n_train": 26,
            "n_test": 5,
        },
    )
    with Session(engine) as session, session.begin():
        session.scalar(select(Dataset).where(Dataset.name == "ntds")).sha256 = "0" * 64
    response = client.get(f"/experiments/{row.json()['id']}/bundle")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "bundle_dataset_changed"


def test_uploaded_bundle_preserves_readable_observations_and_both_hashes(
    client_with_data, tmp_path
):
    import hashlib

    from reliabilitylab.data.registry import load_dataset

    data = load_dataset("ntds")
    raw = ("time\n" + "".join(f"{float(t)!r}\n" for t in data.times)).encode()
    upload = client_with_data.post(
        "/datasets",
        data={"name": "ntds_import", "unit": "days", "data_kind": "failure_times"},
        files={"file": ("events.csv", raw, "text/csv")},
    )
    assert upload.status_code == 201, upload.text
    created = client_with_data.post(
        "/experiments",
        json={
            "dataset": "ntds_import",
            "models": ["go"],
            "mode": "holdout",
            "n_train": 26,
            "n_test": 5,
        },
    )
    assert created.status_code == 201, created.text
    response = client_with_data.get(f"/experiments/{created.json()['id']}/bundle")
    assert response.status_code == 200
    with ZipFile(BytesIO(response.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["data_encoding"] == "normalized_times"
        assert manifest["source_data_sha256"] == hashlib.sha256(raw).hexdigest()
        assert (
            manifest["data_sha256"]
            == hashlib.sha256(archive.read("data.csv")).hexdigest()
        )
    path = tmp_path / "uploaded.zip"
    path.write_bytes(response.content)
    checked = verify_bundle(path)
    assert checked["consistent"], checked["differences"]


def test_bundle_reports_unsupported_model_snapshot(client, monkeypatch):
    from reliabilitylab_api import main

    def unavailable(*_args):
        raise bundle_hook.BundleExportError("bundle_unsupported", "未知快照")

    monkeypatch.setattr(main, "export_saved_bundle", unavailable)
    response = client.get("/experiments/1/bundle")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "bundle_unsupported"
