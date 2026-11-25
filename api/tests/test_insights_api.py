"""Insight endpoints: rules are applied to the same numbers the pages show."""

from fastapi.testclient import TestClient


def _by_code(body):
    return {item["code"]: item for item in body["findings"]}


def test_dataset_insights(client_with_data: TestClient):
    response = client_with_data.get("/datasets/sys1/insights")
    assert response.status_code == 200, response.text
    found = _by_code(response.json())
    assert "在增长" in found["trend"]["statement"]
    assert all(
        item["statement"] and item["method"] and item["principle"]
        for item in response.json()["findings"]
    )
    missing = client_with_data.get("/datasets/nope/insights")
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "unknown_dataset"


def test_experiment_insights_agree_with_the_pages(client_with_data: TestClient):
    created = client_with_data.post(
        "/experiments",
        json={
            "dataset": "sys1",
            "models": ["go", "mo", "jm"],
            "mode": "rolling",
            "rolling": {"start": 100},
        },
    ).json()
    base = f"/experiments/{created['id']}"
    body = client_with_data.get(f"{base}/insights").json()
    found = body["findings"]
    comparison = client_with_data.get(f"{base}/comparison").json()
    first = next(
        row for row in comparison["scopes"]["common"]["models"] if row["rank"] == 1
    )
    assert _by_code(body)["best_mae"]["model"] == first["model"]

    for test in comparison["residual_tests"]:
        item = next(
            f for f in found if f["topic"] == "residual" and f["model"] == test["model"]
        )
        reject = test["ljung_box_p"] < 0.05 or abs(test["runs_z"]) > 1.96
        assert item["code"] == (
            "residual_dependent" if reject else "residual_not_rejected"
        )
    quality = client_with_data.get(f"{base}/prequential").json()
    for row in quality["models"]:
        item = next(
            f
            for f in found
            if f["code"].startswith("u_") and f["model"] == row["model"]
        )
        assert (item["code"] == "u_biased") == (row["u_plot"]["p_value"] < 0.05)


def test_holdout_compares_only_fully_covered_models(client_with_data: TestClient):
    created = client_with_data.post(
        "/experiments",
        json={
            "dataset": "sys1",
            "models": ["go", "mo", "jm"],
            "mode": "holdout",
            "n_train": 100,
            "n_test": 36,
        },
    ).json()
    body = client_with_data.get(f"/experiments/{created['id']}/insights").json()
    missing = {
        f["model"] for f in body["findings"] if f["code"] == "missing_predictions"
    }
    assert missing == {"GO", "JM"}
    # Only MO predicts every point, so no "best" is claimed.
    assert "best_mae" not in _by_code(body)
    assert client_with_data.get("/experiments/9999/insights").status_code == 404


def test_conclusion_carries_release_findings(client_with_data: TestClient):
    body = client_with_data.get(
        "/datasets/sys1/conclusion",
        params={"model": "go", "mission": 285.5, "bootstrap": 20},
    ).json()
    found = _by_code(body)
    assert "已达标" in found["target"]["statement"]
    assert found["remaining"]["model"] == "GO"
