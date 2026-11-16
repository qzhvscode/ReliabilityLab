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
