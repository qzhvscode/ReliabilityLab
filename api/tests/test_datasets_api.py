"""T5.4 acceptance tests: upload, observations, recommendation and curves (A1–A4)."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

INTERVALS = [10.0, 20.0, 15.0, 30.0, 25.0, 40.0, 35.0, 50.0, 45.0, 60.0, 55.0, 70.0]


def _csv(values) -> bytes:
    return ("\n".join(str(value) for value in values) + "\n").encode("utf-8")


def _upload(client: TestClient, name: str, values, data_kind="interfailure_times"):
    return client.post(
        "/datasets",
        files={"file": (f"{name}.csv", _csv(values), "text/csv")},
        data={"name": name, "data_kind": data_kind, "unit": "h"},
    )


def test_uploaded_dataset_is_readable_and_runnable(client_with_data: TestClient):
    """A1: 201, then detail, observations and recommendation all read it back."""
    created = _upload(client_with_data, "upload_a1", INTERVALS)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["source"] == "upload" and body["n"] == len(INTERVALS)

    listing = client_with_data.get("/datasets").json()
    row = next(item for item in listing if item["name"] == "upload_a1")
    assert row["source"] == "upload"

    detail = client_with_data.get("/datasets/upload_a1")
    assert detail.status_code == 200 and detail.json()["source"] == "upload"

    observations = client_with_data.get("/datasets/upload_a1/observations")
    assert observations.status_code == 200
    events = observations.json()["events"]
    assert observations.json()["groups"] is None
    assert [event["interval"] for event in events] == pytest.approx(INTERVALS)
    assert [event["index"] for event in events] == list(range(1, len(INTERVALS) + 1))

    recommendation = client_with_data.get("/datasets/upload_a1/recommendation")
    assert recommendation.status_code == 200
    assert recommendation.json()["scope"] == "full_data"
    assert recommendation.json()["n_used"] == len(INTERVALS)

    created_experiment = client_with_data.post(
        "/experiments",
        json={
            "dataset": "upload_a1",
            "models": ["go"],
            "mode": "holdout",
            "n_train": 8,
            "n_test": 4,
        },
    )
    assert created_experiment.status_code == 201, created_experiment.text
    detail_run = client_with_data.get(
        f"/experiments/{created_experiment.json()['id']}"
    ).json()
    assert [run["model"] for run in detail_run["runs"]] == ["GO"]


def test_grouped_upload_returns_groups(client_with_data: TestClient):
    """A1b: grouped counts are stored with equal one-unit bins."""
    created = _upload(
        client_with_data, "upload_grouped", [3, 5, 4, 6], "grouped_counts"
    )
    assert created.status_code == 201, created.text
    observations = client_with_data.get("/datasets/upload_grouped/observations").json()
    assert observations["events"] is None
    groups = observations["groups"]
    assert [group["count"] for group in groups] == [3, 5, 4, 6]
    assert [group["t_start"] for group in groups] == [0.0, 1.0, 2.0, 3.0]
    assert groups[-1]["t_end"] == 4.0


@pytest.mark.parametrize(
    ("payload", "status", "code"),
    [
        (b"1\nabc\n", 422, "invalid_number"),
        (b"-1\n2\n", 422, "negative_value"),
        (b"", 422, "empty_file"),
        (b"1\n2\n", 422, "invalid_name"),
    ],
)
def test_upload_rejections_use_the_fixed_error_shape(
    client_with_data: TestClient, payload, status, code
):
    """A2: readable reasons in ErrorResponse for the four validation failures."""
    name = "Bad Name" if code == "invalid_name" else "upload_bad"
    response = client_with_data.post(
        "/datasets",
        files={"file": ("bad.csv", payload, "text/csv")},
        data={"name": name, "data_kind": "interfailure_times", "unit": "h"},
    )
    assert response.status_code == status, response.text
    error = response.json()["error"]
    assert error["code"] == code
    assert error["message"] and error["field"]


def test_upload_rejects_duplicate_and_oversized(client_with_data: TestClient):
    """A2: 409 for a builtin name, 413 for size and row limits."""
    duplicate = _upload(client_with_data, "ntds", INTERVALS)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "duplicate_name"

    oversized = client_with_data.post(
        "/datasets",
        files={"file": ("big.csv", b"1\n" * (1024 * 1024 + 1), "text/csv")},
        data={"name": "upload_big", "data_kind": "interfailure_times", "unit": "h"},
    )
    assert oversized.status_code == 413
    assert oversized.json()["error"]["code"] == "file_too_large"

    many = client_with_data.post(
        "/datasets",
        files={"file": ("many.csv", b"1\n" * 10001, "text/csv")},
        data={"name": "upload_many", "data_kind": "interfailure_times", "unit": "h"},
    )
    assert many.status_code == 413
    assert many.json()["error"]["code"] == "too_many_rows"


def test_curve_matches_core_mean_value_and_is_null_without_a_mean_function(
    client_with_data: TestClient,
):
    """A3: GO carries 200 sampled points equal to ``mean_value``; BP is null."""
    from reliabilitylab.data.contracts import from_failure_times
    from reliabilitylab.data.registry import load_dataset
    from reliabilitylab.models.go import GO
    from reliabilitylab.solvers import default_fit_config

    created = client_with_data.post(
        "/experiments",
        json={
            "dataset": "ntds",
            "models": ["go", "bp"],
            "mode": "holdout",
            "n_train": 26,
            "n_test": 5,
        },
    )
    assert created.status_code == 201, created.text
    detail = client_with_data.get(f"/experiments/{created.json()['id']}").json()
    runs = {run["model"]: run for run in detail["runs"]}

    go = runs["GO"]
    assert go["curve"] is not None and len(go["curve"]["t"]) == 200
    data = load_dataset("ntds")
    model = GO()
    model.fit(from_failure_times(data.times[:26], unit=data.unit), default_fit_config())
    grid = np.linspace(0.0, float(data.end_time) * 1.2, 200)
    expected = [model.mean_value(float(t)) for t in grid]
    assert go["curve"]["t"] == pytest.approx(list(grid))
    assert go["curve"]["m"] == pytest.approx(expected, rel=1e-9)

    bp = runs["BP"]
    assert bp["curve"] is None
    assert bp["curve_note"] and "均值函数" in bp["curve_note"]


def test_recommendation_matches_the_core_mapping(client_with_data: TestClient):
    """A4: sys1 and tohma keep the R1 result through the HTTP layer."""
    sys1 = client_with_data.get("/datasets/sys1/recommendation").json()
    primary = [
        item["model"] for item in sys1["recommended"] if item["role"] == "primary"
    ]
    assert primary == ["GO", "MO", "JM"]

    tohma = client_with_data.get("/datasets/tohma/recommendation").json()
    primary = [
        item["model"] for item in tohma["recommended"] if item["role"] == "primary"
    ]
    assert primary == ["ISS"]
    both = {item["model"] for item in tohma["recommended"]}
    assert both == {"ISS", "GO"}


def test_storage_failures_are_not_reported_as_duplicates(monkeypatch, client_with_data):
    """A real database failure is a 500 storage_error, not a 409 duplicate_name."""
    from sqlalchemy.exc import IntegrityError, OperationalError

    from reliabilitylab_api import main

    def boom(*args, **kwargs):
        raise OperationalError("INSERT", {}, Exception("disk full"))

    monkeypatch.setattr(main, "store_uploaded_dataset", boom)
    failed = _upload(client_with_data, "upload_storage", INTERVALS)
    assert failed.status_code == 500, failed.text
    assert failed.json()["error"]["code"] == "storage_error"
    assert "写入失败" in failed.json()["error"]["message"]
    assert "disk full" in failed.json()["error"]["detail"]

    def duplicate(*args, **kwargs):
        raise IntegrityError("INSERT", {}, Exception("UNIQUE constraint failed"))

    monkeypatch.setattr(main, "store_uploaded_dataset", duplicate)
    racing = _upload(client_with_data, "upload_race", INTERVALS)
    assert racing.status_code == 409
    assert racing.json()["error"]["code"] == "duplicate_name"


def test_curve_note_reports_the_real_reason():
    """A failed or boundary fit must not be described as "no mean function"."""
    from reliabilitylab_api.main import _run_detail

    base = {
        "status": "not_identifiable",
        "params": {},
        "std_err": None,
        "log_lik": None,
        "aic": None,
        "elapsed_s": None,
        "warnings": [],
        "solver": "",
        "n_obs": 10,
        "tuning": {},
        "metrics": {},
        "predictions": [],
        "curve": None,
    }
    failed = _run_detail("GO", base)
    assert failed.curve is None
    assert "拟合状态 not_identifiable" in failed.curve_note
    assert "均值函数" not in failed.curve_note

    no_mean = _run_detail("BP", {**base, "status": "ok"})
    assert "均值函数" in no_mean.curve_note

    ok = _run_detail(
        "GO",
        {**base, "status": "ok", "curve": {"t": [0.0, 1.0], "m": [0.0, 1.0]}},
    )
    assert ok.curve is not None and ok.curve_note is None


def test_failed_fit_does_not_draw_a_curve(client_with_data):
    """A failed fit must report its status instead of a curve from bad parameters."""
    assert (
        _upload(client_with_data, "upload_tiny", [10.0, 20.0, 30.0]).status_code == 201
    )
    created = client_with_data.post(
        "/experiments",
        json={
            "dataset": "upload_tiny",
            "models": ["go"],
            "mode": "holdout",
            "n_train": 2,
            "n_test": 1,
        },
    )
    assert created.status_code == 201, created.text
    detail = client_with_data.get(f"/experiments/{created.json()['id']}").json()
    run = detail["runs"][0]
    assert run["status"] != "ok"
    assert run["curve"] is None
    assert "拟合状态" in run["curve_note"]


def test_delete_uploaded_dataset_frees_its_name(client_with_data: TestClient):
    """Deleting removes the data and its notes, and the name can be imported again."""
    assert _upload(client_with_data, "upload_del", INTERVALS).status_code == 201
    target = {
        "page": "dataset",
        "chart": "cumulative",
        "object_kind": "dataset",
        "object_id": "upload_del",
    }
    note = client_with_data.post("/annotations", json={**target, "body": "旧批注"})
    assert note.status_code == 201, note.text

    assert client_with_data.delete("/datasets/upload_del").status_code == 204
    names = {row["name"] for row in client_with_data.get("/datasets").json()}
    assert "upload_del" not in names
    assert client_with_data.delete("/datasets/upload_del").status_code == 404

    other = INTERVALS[:-1]
    assert _upload(client_with_data, "upload_del", other).json()["n"] == len(other)
    assert client_with_data.get("/annotations", params=target).json() == []


def test_delete_refuses_builtin_and_used_datasets(client_with_data: TestClient):
    """Registry data is protected; saved experiments go only when asked for."""
    builtin = client_with_data.delete("/datasets/ntds")
    assert builtin.status_code == 409
    assert builtin.json()["error"]["code"] == "builtin_dataset"
    assert client_with_data.get("/datasets/ntds").status_code == 200

    assert _upload(client_with_data, "upload_used", INTERVALS).status_code == 201
    spec = {"models": ["go"], "mode": "holdout", "n_train": 8, "n_test": 4}
    used = client_with_data.post(
        "/experiments", json={"dataset": "upload_used", **spec}
    )
    kept = client_with_data.post(
        "/experiments", json={**spec, "dataset": "ntds", "n_train": 26}
    )
    assert used.status_code == kept.status_code == 201
    used_url = f"/experiments/{used.json()['id']}"

    refused = client_with_data.delete("/datasets/upload_used")
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "dataset_in_use"
    assert "1 个实验" in refused.json()["error"]["message"]
    assert client_with_data.get(used_url).status_code == 200

    forced = client_with_data.delete(
        "/datasets/upload_used", params={"with_experiments": True}
    )
    assert forced.status_code == 204
    assert client_with_data.get(used_url).status_code == 404
    kept_url = f"/experiments/{kept.json()['id']}"
    assert client_with_data.get(kept_url).status_code == 200
