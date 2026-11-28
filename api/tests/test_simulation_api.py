"""Simulation routes share the worker and preserve data provenance."""

import time
from threading import Event

import pytest
from fastapi.testclient import TestClient

from reliabilitylab_api import jobs, main

PAYLOAD = {
    "model": "go",
    "params": {"a": 100, "b": 0.01},
    "horizon": 300,
    "reps": 4,
    "seed": 0,
}


def test_completed_simulation_is_not_persisted_as_experiment(
    client_with_data: TestClient,
):
    response = client_with_data.post("/simulation-jobs", json=PAYLOAD)
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["created_at"] and body["total"] == 4
    url = f"/simulation-jobs/{body['id']}"
    for _ in range(100):
        current = client_with_data.get(url)
        assert current.status_code == 200, current.text
        result = current.json()
        if result["status"] not in ("queued", "running"):
            break
        time.sleep(0.02)
    assert result["status"] == "done", result
    assert result["started_at"] and result["finished_at"]
    assert result["result"]["label"] == "模拟数据"
    assert result["done"] == 4
    assert result["result"]["parameters"]["a"]["wald_all"]["total"] == 4
    assert isinstance(result["result"]["replications"][0]["seed"], str)
    assert client_with_data.get("/experiment-jobs").json() == []
    assert client_with_data.get("/experiments").json() == []
    assert client_with_data.get(f"/experiment-jobs/{body['id']}").status_code == 404


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"params": {"a": 1}}, "missing_simulation_params"),
        ({"params": {"a": 1, "b": 1, "other": 1}}, "extra_simulation_params"),
        ({"params": {"a": 1, "b": 0}}, "invalid_simulation_params"),
        ({"reps": 2001}, "invalid_simulation_request"),
        ({"horizon": 1e10}, "invalid_simulation_request"),
        ({"params": {"a": 1e8, "b": 1}}, "simulation_too_large"),
    ],
)
def test_validation(client: TestClient, overrides, code):
    result = client.post("/simulation-jobs", json={**PAYLOAD, **overrides})
    assert result.status_code == 422, result.text
    assert result.json()["error"]["code"] == code


def test_cancel_and_simulation_share_experiment_queue(client_with_data, monkeypatch):
    started, released = Event(), Event()

    def pause(*_args, on_step, **_kwargs):
        started.set()
        assert released.wait(4)
        on_step(1, 4)
        pytest.fail("cancelled job passed the cancellation checkpoint")

    monkeypatch.setattr(main, "simulate", pause)
    monkeypatch.setattr(jobs, "MAX_WAITING", 1)
    response = client_with_data.post("/simulation-jobs", json=PAYLOAD)
    assert response.status_code == 202, response.text
    assert started.wait(2)
    try:
        experiment = client_with_data.post(
            "/experiment-jobs",
            json={
                "dataset": "ntds",
                "models": ["go"],
                "mode": "holdout",
                "n_train": 26,
                "n_test": 5,
            },
        )
        assert experiment.status_code == 429
        assert experiment.json()["error"]["code"] == "too_many_jobs"
        key = response.json()["id"]
        assert client_with_data.delete(f"/simulation-jobs/{key}").json()[
            "cancel_requested"
        ]
    finally:
        released.set()
    for _ in range(100):
        cancelled = client_with_data.get(f"/simulation-jobs/{key}").json()
        if cancelled["status"] == "cancelled":
            break
        time.sleep(0.02)
    assert cancelled["status"] == "cancelled" and cancelled["result"] is None
    for request in (client_with_data.get, client_with_data.delete):
        missing = request("/simulation-jobs/unknown")
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "unknown_job"
