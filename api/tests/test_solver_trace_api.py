"""Trace the fitting path exposed by the diagnostic routes."""

import pytest
from fastapi.testclient import TestClient
from test_api import NTDS


def test_go_trace_terminal_equals_persisted_experiment_fit(
    client_with_data: TestClient,
):
    created = client_with_data.post("/experiments", json={**NTDS, "models": ["go"]})
    assert created.status_code == 201, created.text
    fit = client_with_data.get(f"/experiments/{created.json()['id']}").json()["runs"][0]
    response = client_with_data.get("/datasets/ntds/solver-trace?model=go&n_train=26")
    assert response.status_code == 200, response.text
    trace = response.json()
    assert trace["status"] == "ok" and trace["params"] == fit["params"]
    chosen = trace["attempts"][trace["selected_start"]]
    assert chosen["points"][-1]["x"] == [
        fit["params"][key] for key in trace["param_names"]
    ]
    assert trace["sampling"] == "none"


def test_iss_traces_profile_starts_and_final_confirmation(client_with_data: TestClient):
    response = client_with_data.get("/datasets/ntds/solver-trace?model=iss&n_train=26")
    assert response.status_code == 200, response.text
    trace = response.json()
    assert trace["status"] == "ok"
    profile = [row for row in trace["attempts"] if row["stage"] == "profile"]
    assert len(profile) == 20
    assert sum(row["selected"] for row in profile) == 1
    assert trace["attempts"][trace["selected_start"]]["stage"] == "profile"
    confirmation = trace["attempts"][-1]
    assert confirmation["stage"] == "confirmation"
    assert confirmation["points"][-1]["x"] == [
        trace["params"][key] for key in trace["param_names"]
    ]
    assert max(row["n_iter"] for row in profile) > 1


def test_gm_golden_and_go_failure_display(client_with_data: TestClient):
    response = client_with_data.get("/datasets/ntds/gm11-steps?n_train=26")
    assert response.status_code == 200, response.text
    steps = response.json()
    assert steps["a"] == pytest.approx(-0.14804643)
    assert steps["b"] == pytest.approx(105.659804)
    assert steps["next_interval"] == pytest.approx(67.569140, abs=1e-6)
    failed = client_with_data.get("/datasets/sys1g/solver-trace?model=go").json()
    assert failed["status"] == "not_identifiable"
    assert failed["params"] is None


@pytest.mark.parametrize(
    ("route", "code"),
    [
        ("missing/solver-trace?model=go", "unknown_dataset"),
        ("ntds/solver-trace?model=invalid", "unsupported_model"),
        ("ntds/solver-trace?model=go&n_train=35", "invalid_n_train"),
        ("tohma/solver-trace?model=jm", "event_data_required"),
        ("tohma/gm11-steps?n_train=20", "event_data_required"),
        ("tohma/gm11-steps", "event_data_required"),
        ("ntds/gm11-steps?m=35", "invalid_window"),
    ],
)
def test_diagnostics_endpoint_validation(client_with_data: TestClient, route, code):
    response = client_with_data.get(f"/datasets/{route}")
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == code


def test_degenerate_grey_window_returns_fit_error(client_with_data: TestClient):
    body = "interval\n1\n0\n0\n0\n"
    imported = client_with_data.post(
        "/datasets",
        data={
            "name": "gm_degenerate",
            "data_kind": "interfailure_times",
            "unit": "days",
        },
        files={"file": ("intervals.csv", body, "text/csv")},
    )
    assert imported.status_code == 201, imported.text
    result = client_with_data.get("/datasets/gm_degenerate/gm11-steps?m=4")
    assert result.status_code == 422, result.text
    assert result.json()["error"]["code"] == "gm11_fit_failed"
