"""Audit, ensembles, sensitivity and report endpoints."""

import pytest
from fastapi.testclient import TestClient
from reliabilitylab.ensemble.audit import AuditSpec
from reliabilitylab.ensemble.rolling import combine_all
from reliabilitylab.experiment import ExperimentSpec, run_audit, run_experiment
from reliabilitylab.validation.rolling import RollingSpec, compare_rolling

from reliabilitylab_api import main


def test_ensembles_match_core_and_are_not_stored(client_with_data: TestClient):
    spec = {
        "dataset": "ntds",
        "models": ["jm", "go", "mo"],
        "mode": "rolling",
        "rolling": {"start": 20},
    }
    eid = client_with_data.post("/experiments", json=spec).json()["id"]
    plain = client_with_data.get(f"/experiments/{eid}/comparison").json()
    full = client_with_data.get(
        f"/experiments/{eid}/comparison", params={"ensembles": True}
    ).json()
    core = run_experiment(
        ExperimentSpec("ntds", ("jm", "go", "mo"), "rolling", rolling=RollingSpec(20)),
        record_logpdf=True,
    )
    results = dict(core.results)
    results.update(combine_all(core.results))
    board = compare_rolling(results)
    common = full["scopes"]["common"]
    assert common["indices"] == list(board.indices)
    assert {r["model"] for r in common["models"]} == set(results)
    for row in common["models"]:
        assert row["rank"] == board.ranks[row["model"]]
        assert row["metrics"]["mae"] == pytest.approx(
            board.common[row["model"]].mae, rel=1e-9
        )
    names = {r["model"] for r in plain["scopes"]["common"]["models"]}
    assert names == {"JM", "GO", "MO"}
    again = client_with_data.get(f"/experiments/{eid}").json()
    assert {run["model"] for run in again["runs"]} == {"JM", "GO", "MO"}


def test_audit_matches_core_and_validates(client_with_data: TestClient, monkeypatch):
    spec = AuditSpec(26, 5, tail=4)
    core = run_audit("ntds", spec, ["jm", "go", "mo"])
    monkeypatch.setattr(main, "run_audit", lambda *args, **kwargs: core)
    body = client_with_data.get(
        "/datasets/ntds/audit", params={"n_train": 26, "n_test": 5, "tail": 4}
    ).json()
    assert body["best_single"] == core.best_single()[0]
    for row in body["rows"]:
        want = core.row(row["approach"], row["method"])
        assert row["metrics"]["mae"] == pytest.approx(want.metrics.mae)
    for params, code in (
        ({"n_train": 30, "n_test": 30}, "invalid_parameter"),
        ({"n_train": 26, "n_test": 5, "tail": 26}, "invalid_parameter"),
    ):
        bad = client_with_data.get("/datasets/ntds/audit", params=params)
        assert bad.status_code == 422 and bad.json()["error"]["code"] == code
    grouped = client_with_data.get(
        "/datasets/tohma/audit", params={"n_train": 5, "n_test": 5}
    )
    assert grouped.json()["error"]["code"] == "not_applicable"


def test_sensitivity(client_with_data: TestClient):
    url = "/datasets/sys1/sensitivity"
    body = client_with_data.get(url, params={"model": "go", "mission": 285.5}).json()
    waits = [point["wait"] for point in body["points"]]
    assert waits == sorted(waits) and waits[0] == 0
    for params, code in (
        ({"model": "bp", "mission": 1}, "unsupported_model"),
        ({"model": "go", "mission": 0}, "invalid_parameter"),
    ):
        bad = client_with_data.get(url, params=params)
        assert bad.status_code == 422 and bad.json()["error"]["code"] == code


def test_report_is_a_download_for_builtin_data_only(
    client_with_data: TestClient, monkeypatch
):
    monkeypatch.setattr(main, "_render_report", lambda name: b"<html>ok</html>")
    ok = client_with_data.get("/datasets/ntds/report")
    assert ok.status_code == 200 and ok.content == b"<html>ok</html>"
    assert "attachment" in ok.headers["content-disposition"]
    client_with_data.post(
        "/datasets",
        files={"file": ("a.csv", b"1\n2\n3\n", "text/csv")},
        data={"name": "mine", "data_kind": "interfailure_times", "unit": "h"},
    )
    bad = client_with_data.get("/datasets/mine/report")
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "not_applicable"
