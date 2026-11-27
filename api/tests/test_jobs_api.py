"""Background experiments, upload preview and the data health endpoint."""

import time
from threading import Event

import pytest
from fastapi.testclient import TestClient

from reliabilitylab_api import main
from reliabilitylab_api.jobs import MAX_KEPT, MAX_WAITING, JobManager, TooManyJobs

NTDS = {
    "dataset": "ntds",
    "models": ["go", "mo"],
    "mode": "rolling",
    "rolling": {"start": 28},
}


def _wait(client: TestClient, job_id: str, timeout: float = 120) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/experiment-jobs/{job_id}").json()
        if job["status"] in {"done", "failed", "cancelled"}:
            return job
        time.sleep(0.05)
    raise AssertionError(f"job did not finish: {job}")


def test_a_job_stores_the_same_experiment_as_the_synchronous_run(
    client_with_data: TestClient,
):
    sync = client_with_data.post("/experiments", json=NTDS).json()
    accepted = client_with_data.post("/experiment-jobs", json=NTDS)
    assert accepted.status_code == 202
    assert accepted.json()["status"] in {"queued", "running", "saving", "done"}
    job = _wait(client_with_data, accepted.json()["id"])
    assert job["status"] == "done" and job["error"] is None
    assert job["done"] == job["total"] == 12
    a = client_with_data.get(f"/experiments/{sync['id']}/predictions").json()
    b = client_with_data.get(f"/experiments/{job['experiment_id']}/predictions").json()
    assert a == b
    listed = client_with_data.get("/experiment-jobs").json()
    assert job["id"] in {j["id"] for j in listed}


def test_jobs_are_validated_before_they_are_accepted(client_with_data: TestClient):
    bad = client_with_data.post("/experiment-jobs", json={**NTDS, "models": ["nope"]})
    assert bad.status_code == 422 and "未知模型" in bad.text
    assert client_with_data.get("/experiment-jobs").json() == []
    for call in (client_with_data.get, client_with_data.delete):
        missing = call("/experiment-jobs/none")
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "unknown_job"


def test_cancelling_a_running_job_stores_nothing(client_with_data, monkeypatch):
    started, go_on = Event(), Event()
    original = main.run_experiment

    def slow(spec, *, on_progress=None, **kwargs):
        def step(progress):
            on_progress(progress)
            started.set()
            assert go_on.wait(30)

        return original(spec, on_progress=step, **kwargs)

    monkeypatch.setattr(main, "run_experiment", slow)
    job = client_with_data.post("/experiment-jobs", json=NTDS).json()
    queued = client_with_data.post("/experiment-jobs", json=NTDS).json()
    assert started.wait(30)
    running = client_with_data.get(f"/experiment-jobs/{job['id']}").json()
    assert running["status"] == "running" and running["model"] == "GO"
    waiting = client_with_data.delete(f"/experiment-jobs/{queued['id']}").json()
    assert waiting["status"] == "cancelled"
    asked = client_with_data.delete(f"/experiment-jobs/{job['id']}").json()
    assert asked["cancel_requested"] and asked["status"] == "running"
    go_on.set()
    assert _wait(client_with_data, job["id"])["status"] == "cancelled"
    assert client_with_data.get("/experiments").json() == []


def test_a_crash_is_reported_and_does_not_block_the_next_job(
    client_with_data, monkeypatch
):
    with monkeypatch.context() as patch:

        def broken(*_args, **_kwargs):
            raise RuntimeError("boom")

        patch.setattr(main, "run_experiment", broken)
        first = client_with_data.post("/experiment-jobs", json=NTDS).json()
        failed = _wait(client_with_data, first["id"])
    assert failed["status"] == "failed" and failed["error"] == "RuntimeError: boom"
    second = client_with_data.post("/experiment-jobs", json=NTDS).json()
    assert _wait(client_with_data, second["id"])["status"] == "done"


def test_manager_limits_the_queue_and_forgets_old_jobs():
    manager = JobManager()
    gate = Event()
    for _ in range(MAX_WAITING):
        manager.submit("d", "holdout", ("go",), lambda _p, _s: gate.wait(30) and 1)
    with pytest.raises(TooManyJobs):
        manager.submit("d", "holdout", ("go",), lambda _p, _s: 1)
    gate.set()
    deadline = time.monotonic() + 30
    for _ in range(MAX_KEPT + 5):
        while True:
            try:
                manager.submit("d", "holdout", ("go",), lambda _p, _s: 1)
                break
            except TooManyJobs:
                assert time.monotonic() < deadline
                time.sleep(0.01)
    manager.close()
    assert len(manager.all()) == MAX_KEPT


def test_close_stops_a_running_job():
    manager = JobManager()
    entered = Event()

    def work(on_progress, _save):
        entered.set()
        while True:
            on_progress(main.Progress("GO", 0, 1, 0, 1))
            time.sleep(0.01)

    job = manager.submit("d", "rolling", ("go",), work)
    assert entered.wait(10)
    manager.close()
    assert manager.get(job.id).status == "cancelled"


def _preview(client, text, **form):
    return client.post(
        "/datasets/preview",
        files={"file": ("x.csv", text.encode(), "text/csv")},
        data=form,
    )


def test_preview_suggests_checks_and_stores_nothing(client_with_data: TestClient):
    before = len(client_with_data.get("/datasets").json())
    body = _preview(client_with_data, "gap\n5.5\n2\n9\n", unit="h").json()
    assert body["has_header"] and body["n_rows"] == 3 and body["columns"] == ["gap"]
    assert body["suggested_kind"] == "interfailure_times"
    assert body["confidence"] == "medium" and "确认" in body["reason"]
    kinds = {k["data_kind"]: k for k in body["kinds"]}
    assert kinds["interfailure_times"]["error"] is None
    assert kinds["interfailure_times"]["findings"]
    assert "从不下降" in kinds["failure_times"]["error"]
    assert "整数" in kinds["grouped_counts"]["error"]
    assert len(client_with_data.get("/datasets").json()) == before


def test_preview_asks_for_a_column_and_upload_uses_it(client_with_data: TestClient):
    text = "index,gap\n1,5\n2,3\n3,8\n"
    body = _preview(client_with_data, text).json()
    assert body["columns"] == ["index", "gap"]
    assert body["column"] is None and body["kinds"] == []
    chosen = _preview(client_with_data, text, column=1).json()
    assert chosen["suggested_kind"] == "interfailure_times"
    assert _preview(client_with_data, text, column=7).status_code == 422
    made = client_with_data.post(
        "/datasets",
        files={"file": ("x.csv", text.encode(), "text/csv")},
        data={
            "name": "two-cols",
            "data_kind": "interfailure_times",
            "unit": "h",
            "column": 1,
        },
    )
    assert made.status_code == 201, made.text
    assert made.json()["name"] == "two-cols"
    assert client_with_data.get("/datasets/two-cols").json()["name"] == "two-cols"
    events = client_with_data.get("/datasets/two-cols/observations").json()["events"]
    assert [e["interval"] for e in events] == [5.0, 3.0, 8.0]


@pytest.mark.parametrize("text", ["", "\n\n", "1\nx\n", "1\n-2\n"])
def test_preview_rejects_what_cannot_be_read(client_with_data: TestClient, text):
    response = _preview(client_with_data, text)
    assert response.status_code == 422 and response.json()["error"]["code"]


@pytest.mark.parametrize(
    ("text", "extra", "code", "field"),
    [
        ("3\n2\n", {}, "non_monotonic_times", "file"),
        ("1\n2\n", {"end_time": 1.5}, "invalid_parameter", "end_time"),
        ("1\n2\n", {"unit": " "}, "invalid_parameter", "unit"),
    ],
)
def test_upload_names_the_real_problem(client_with_data, text, extra, code, field):
    response = client_with_data.post(
        "/datasets",
        files={"file": ("x.csv", text.encode(), "text/csv")},
        data={"name": "bad", "data_kind": "failure_times", "unit": "h", **extra},
    )
    error = response.json()["error"]
    assert (response.status_code, error["code"], error["field"]) == (422, code, field)


def test_health_endpoint(client_with_data: TestClient):
    codes = {
        f["code"]
        for f in client_with_data.get("/datasets/sys1/health").json()["findings"]
    }
    assert {"sample_size", "zero_intervals", "granularity", "outliers"} <= codes
    grouped = client_with_data.get("/datasets/tohma/health").json()["findings"]
    assert grouped[0]["code"] == "grouped"
    assert client_with_data.get("/datasets/none/health").status_code == 422
