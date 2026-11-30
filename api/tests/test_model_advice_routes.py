"""End-to-end offline advice, selection and model lifetime."""

import json
import time

from reliabilitylab.cli import app
from typer.testing import CliRunner

from reliabilitylab_api import main
from reliabilitylab_api.assistant import AssistantSettings


def wait_job(client, path):
    until = time.monotonic() + 100
    while time.monotonic() < until:
        response = client.get(path)
        assert response.status_code == 200, response.text
        body = response.json()
        if body["status"] not in {"queued", "running", "saving"}:
            assert body["status"] == "done", body
            return body
        time.sleep(0.2)
    raise AssertionError("后台任务超时")


def test_offline_grouped_advice_and_model_lifecycle(client_with_data, tmp_path):
    client = client_with_data
    client.app.dependency_overrides[main.assistant_settings] = lambda: (
        AssistantSettings(_env_file=None, deepseek_api_key="")
    )
    catalog = client.get("/model-catalog").json()
    assert len(catalog) >= 10
    path = "/datasets/tohma/model-advice-jobs"
    assert client.post(path, json={"n_train": 111}).status_code == 422
    created = client.post(
        path, json={"n_train": 83, "tags": ["s_shaped"], "use_ai": True}
    )
    assert created.status_code == 202, created.text
    task_path = f"{path}/{created.json()['id']}"
    assert client.get(f"/experiment-jobs/{created.json()['id']}").status_code == 404
    done = wait_job(client, task_path)["result"]
    assert done["ai"]["status"] == "disabled"
    assert done["ai"]["sent_context"] is None
    assert done["assessment"]["evaluation_target"] == "interval_failure_count"
    best = next(row for row in done["candidates"] if row["rank"] == 1)
    rejected = client.post(
        task_path + "/select",
        json={
            "candidate_id": best["id"],
            "experiment": {
                "dataset": "tohma",
                "mode": "holdout",
                "n_train": 82,
                "n_test": 3,
            },
        },
    )
    assert rejected.status_code == 422
    chosen = client.post(
        task_path + "/select",
        json={
            "candidate_id": best["id"],
            "experiment": {
                "dataset": "tohma",
                "mode": "holdout",
                "n_train": 83,
                "n_test": 3,
            },
        },
    )
    assert chosen.status_code == 202, chosen.text
    experiment_job = wait_job(client, f"/experiment-jobs/{chosen.json()['id']}")
    experiment_url = f"/experiments/{experiment_job['experiment_id']}"
    experiment = client.get(experiment_url).json()
    key = experiment["spec"]["selection"]["model_key"]
    assert experiment["spec"]["evaluation_target"] == "interval_failure_count"
    assert (
        experiment["spec"]["formula_snapshots"][key]["expression"] == best["expression"]
    )
    assert len(experiment["spec"]["formula_snapshots"][key]["sha256"]) == 64
    assert len(client.get(experiment_url + "/predictions").json()) == 3
    assert all(
        row["point"] is not None
        for row in client.get(experiment_url + "/predictions").json()
    )
    assert key not in {row["key"] for row in client.get("/models").json()}
    promoted = client.post(f"/custom-models/{key}/promote")
    assert promoted.status_code == 200, promoted.text
    assert promoted.json()["scope"] == "library"
    assert key in {row["key"] for row in client.get("/models").json()}
    new = client.post(
        "/experiments",
        json={
            "dataset": "tohma",
            "models": [key],
            "mode": "holdout",
            "n_train": 83,
            "n_test": 3,
        },
    )
    assert new.status_code == 201, new.text
    new_detail = client.get(f"/experiments/{new.json()['id']}").json()
    assert new_detail["runs"][0]["params"] == experiment["runs"][0]["params"]
    assert new_detail["runs"][0]["metrics"] == experiment["runs"][0]["metrics"]
    assert client.post(f"/custom-models/{key}/retire").status_code == 200
    assert key not in {row["key"] for row in client.get("/models").json()}
    assert client.get(experiment_url).json() == experiment
    saved = tmp_path / "experiment.json"
    saved.write_text(json.dumps(experiment), encoding="utf-8")
    replay = CliRunner().invoke(app, ["models", "replay", str(saved)])
    assert replay.exit_code == 0, replay.output
    model = json.loads(replay.stdout)["models"][key.upper()]
    assert model["params"] == experiment["runs"][0]["params"]
    assert model["mae"] == experiment["runs"][0]["metrics"]["all"]["mae"]["value"]
