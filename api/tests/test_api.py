"""REST contract tests: normal paths, validation, metrics and OpenAPI sync."""

import pytest
import yaml
from fastapi.testclient import TestClient
from reliabilitylab.experiment import ExperimentSpec, run_experiment

NTDS = {
    "dataset": "ntds",
    "models": ["jm"],
    "mode": "holdout",
    "n_train": 26,
    "n_test": 5,
}


def test_all_endpoints_normal_paths(client_with_data: TestClient):
    """F1: every endpoint answers with its documented shape."""
    health = client_with_data.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "database": "ok", "detail": None}

    datasets = client_with_data.get("/datasets")
    assert datasets.status_code == 200
    by_name = {row["name"]: row for row in datasets.json()}
    assert by_name["ntds"]["n_failures"] == 34
    assert by_name["ntds"]["trend"] == "GROWTH"
    assert by_name["ntds"]["data_kind"] == "interfailure_times"
    assert len(by_name) == 35

    detail = client_with_data.get("/datasets/ntds")
    assert detail.status_code == 200
    body = detail.json()
    assert body["n"] == 34
    assert body["trend"]["category"] == "GROWTH"
    assert [point["k"] for point in body["laplace"]] == list(range(2, 35))
    assert all(
        point["u"] is None or isinstance(point["u"], float) for point in body["laplace"]
    )

    models = client_with_data.get("/models")
    assert models.status_code == 200
    assert {row["key"] for row in models.json()} == {
        "jm",
        "go",
        "mo",
        "iss",
        "arima",
        "bp",
        "svr",
        "gm11",
    }
    assert all(row["full_name"] and row["family"] for row in models.json())

    created = client_with_data.post("/experiments", json=NTDS)
    assert created.status_code == 201
    record = created.json()
    assert record["dataset"] == "ntds" and record["mode"] == "holdout"
    assert record["status"] in {"ok", "ok_with_missing"}
    assert record["n_models"] == 1

    listing = client_with_data.get("/experiments", params={"limit": 5})
    assert listing.status_code == 200
    assert record["id"] in {row["id"] for row in listing.json()}

    experiment = client_with_data.get(f"/experiments/{record['id']}")
    assert experiment.status_code == 200
    detail_body = experiment.json()
    assert len(detail_body["dataset_sha256"]) == 64
    assert [run["model"] for run in detail_body["runs"]] == ["JM"]
    assert set(detail_body["runs"][0]["metrics"]["all"]) == {
        "mae",
        "ae",
        "mspe",
        "rmse",
        "r2",
    }

    predictions = client_with_data.get(f"/experiments/{record['id']}/predictions")
    assert predictions.status_code == 200
    assert len(predictions.json()) == 5
    assert {row["model"] for row in predictions.json()} == {"JM"}
    filtered = client_with_data.get(
        f"/experiments/{record['id']}/predictions", params={"model": "jm"}
    )
    assert filtered.status_code == 200 and len(filtered.json()) == 5


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({**NTDS, "dataset": "no-such-data"}, "未知数据集"),
        ({**NTDS, "models": ["nope"]}, "未知模型"),
        ({**NTDS, "models": ["jm", "JM"]}, "重复"),
        ({**NTDS, "n_train": 30, "n_test": 5}, "窗口越界"),
        ({**NTDS, "n_test": None}, "需要 n_train 与 n_test"),
        (
            {
                "dataset": "tohma",
                "models": ["jm"],
                "mode": "holdout",
                "n_train": 5,
                "n_test": 5,
            },
            "分组评测支持",
        ),
        (
            {
                "dataset": "ntds",
                "models": ["jm"],
                "mode": "rolling",
                "n_train": 20,
                "rolling": {"start": 26},
            },
            "不接受 n_train",
        ),
        (
            {
                "dataset": "ntds",
                "models": ["jm"],
                "mode": "rolling",
                "rolling": {"start": 40},
            },
            "窗口越界",
        ),
    ],
)
def test_invalid_parameters_return_422(client_with_data: TestClient, payload, message):
    """F2: invalid datasets, models and windows are rejected with Chinese detail."""
    response = client_with_data.post("/experiments", json=payload)
    assert response.status_code == 422
    assert message in response.json()["detail"]


def test_detail_metrics_match_direct_run(client_with_data: TestClient):
    """F3: persisted metrics equal a fresh core run for the same specification."""
    expected = run_experiment(
        ExperimentSpec("ntds", ("jm", "go"), "holdout", n_train=26, n_test=5)
    )
    created = client_with_data.post(
        "/experiments", json={**NTDS, "models": ["jm", "go"]}
    )
    assert created.status_code == 201
    detail = client_with_data.get(f"/experiments/{created.json()['id']}").json()
    for name, model in expected.results.items():
        run = next(item for item in detail["runs"] if item["model"] == name)
        for metric in ("mae", "ae", "mspe", "rmse", "r2"):
            want = getattr(model.metrics, metric)
            got = run["metrics"]["all"][metric]["value"]
            if want is None:
                assert got is None
            else:
                assert got == pytest.approx(want, rel=1e-12, abs=1e-12)


def test_nonfinite_predictions_serialize_as_null(client_with_data: TestClient):
    """F5: a legitimate missing median is null with its status preserved."""
    created = client_with_data.post(
        "/experiments",
        json={
            "dataset": "sys1",
            "models": ["go"],
            "mode": "holdout",
            "n_train": 100,
            "n_test": 36,
        },
    )
    assert created.status_code == 201
    assert created.json()["status"] == "ok_with_missing"
    rows = client_with_data.get(
        f"/experiments/{created.json()['id']}/predictions", params={"model": "go"}
    ).json()
    missing = [row for row in rows if row["status"] == "no_finite_median"]
    assert len(missing) == 3
    assert all(row["point"] is None and row["median"] is None for row in missing)


def test_unknown_experiment_and_model_filter(client_with_data: TestClient):
    """404 for unknown experiments; 422 for a model not present in the run."""
    assert client_with_data.get("/experiments/9999").status_code == 404
    created = client_with_data.post("/experiments", json=NTDS).json()
    missing = client_with_data.get(
        f"/experiments/{created['id']}/predictions", params={"model": "go"}
    )
    assert missing.status_code == 422
    assert "没有模型" in missing.json()["detail"]


def test_openapi_yaml_matches_generated_schema():
    """F4: the committed contract is exactly what the code generates."""
    from reliabilitylab_api.main import app
    from reliabilitylab_api.openapi_export import TARGET, render_openapi

    assert TARGET.is_file(), "先运行 python -m reliabilitylab_api.openapi_export"
    committed_text = TARGET.read_text(encoding="utf-8")
    committed = yaml.safe_load(committed_text)
    generated = app.openapi()
    assert committed == generated
    assert yaml.safe_load(render_openapi(app)) == committed
    paths = committed["paths"]
    assert set(paths) == {
        "/model-catalog",
        "/datasets/{name}/model-advice-jobs",
        "/datasets/{name}/model-advice-jobs/{job_id}",
        "/datasets/{name}/model-advice-jobs/{job_id}/select",
        "/custom-models/{key}/promote",
        "/custom-models/{key}/retire",
        "/health",
        "/datasets",
        "/datasets/{name}",
        "/datasets/{name}/observations",
        "/datasets/{name}/recommendation",
        "/datasets/{name}/insights",
        "/datasets/{name}/sensitivity",
        "/datasets/{name}/audit",
        "/datasets/{name}/report",
        "/datasets/{name}/profile",
        "/datasets/{name}/solver-trace",
        "/datasets/{name}/gm11-steps",
        "/datasets/{name}/conclusion",
        "/models",
        "/custom-models",
        "/custom-models/check",
        "/custom-models/{key}",
        "/experiments",
        "/experiments/{experiment_id}",
        "/experiments/{experiment_id}/predictions",
        "/experiments/{experiment_id}/bundle",
        "/experiments/{experiment_id}/comparison",
        "/experiments/{experiment_id}/prequential",
        "/experiments/{experiment_id}/insights",
        "/experiments/{experiment_id}/check-text",
        "/survey",
        "/annotations",
        "/annotations/{note_id}",
        "/export/talk",
        "/simulation-jobs",
        "/simulation-jobs/{job_id}",
        "/experiments/{experiment_id}/assistant",
        "/assistant/status",
        "/experiment-jobs",
        "/experiment-jobs/{job_id}",
        "/datasets/preview",
        "/datasets/{name}/health",
    }
    operations = sum(
        method in {"get", "post", "put", "patch", "delete"}
        for item in paths.values()
        for method in item
    )
    assert operations == 52
    schemas = committed["components"]["schemas"]
    for name in (
        "ErrorResponse",
        "ErrorDetail",
        "Observations",
        "Recommendation",
        "Curve",
        "Comparison",
        "Prequential",
        "Profile",
        "Conclusion",
        "NumberCheck",
        "NumberCheckMatch",
        "NumberCheckRequest",
    ):
        assert name in schemas
    assert "source" in schemas["DatasetSummary"]["required"]
    assert "curve" in schemas["RunDetail"]["required"]


def test_dataset_list_caches_eda_by_checksum(client_with_data: TestClient, monkeypatch):
    """T4.4: the second /datasets call reuses the EDA computed for the same CSV."""
    from reliabilitylab_api import main

    main.cached_summary.cache_clear()
    calls = []
    original = main.summarize

    def counting(data):
        calls.append(1)
        return original(data)

    monkeypatch.setattr(main, "summarize", counting)
    first = client_with_data.get("/datasets")
    assert first.status_code == 200
    warm = len(calls)
    assert warm > 0
    second = client_with_data.get("/datasets")
    assert second.status_code == 200
    assert second.json() == first.json()
    assert len(calls) == warm  # cached: no recomputation
    main.cached_summary.cache_clear()
