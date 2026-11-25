"""Custom formulas: checked, stored, usable in experiments, never executed."""

import pytest
from fastapi.testclient import TestClient
from reliabilitylab.models.registry import builtin_registry, model_registry

GOOD = {"key": "delayed", "expression": "a*(1-(1+b*t)*exp(-b*t))"}


@pytest.fixture(autouse=True)
def restore_registry():
    from reliabilitylab.models.registry import unregister_model

    from reliabilitylab_api import main

    yield
    for key in list(main._CUSTOM):
        unregister_model(key)
    main._CUSTOM.clear()
    assert set(model_registry()) == set(builtin_registry())


def test_check_does_not_save(client_with_data: TestClient):
    body = client_with_data.post("/custom-models/check", json=GOOD)
    assert body.status_code == 200, body.text
    assert body.json()["admitted"] and body.json()["params"] == ["a", "b"]
    assert client_with_data.get("/custom-models").json() == []


def test_save_use_and_delete(client_with_data: TestClient):
    assert client_with_data.post("/custom-models", json=GOOD).status_code == 201
    again = client_with_data.post("/custom-models", json=GOOD)
    assert again.status_code == 409
    keys = {row["key"] for row in client_with_data.get("/models").json()}
    assert "delayed" in keys
    created = client_with_data.post(
        "/experiments",
        json={
            "dataset": "sys1",
            "models": ["go", "delayed"],
            "mode": "rolling",
            "rolling": {"start": 120},
        },
    )
    assert created.status_code == 201, created.text
    eid = created.json()["id"]
    assert client_with_data.delete("/custom-models/delayed").status_code == 204
    assert "delayed" not in {r["key"] for r in client_with_data.get("/models").json()}
    runs = client_with_data.get(f"/experiments/{eid}").json()["runs"]
    assert {run["model"] for run in runs} == {"GO", "DELAYED"}
    quality = client_with_data.get(f"/experiments/{eid}/prequential").json()
    assert any(m["model"] == "DELAYED" and m["u_plot"] for m in quality["models"])
    gone = client_with_data.delete("/custom-models/delayed")
    assert gone.status_code == 404
    unknown = client_with_data.post(
        "/experiments",
        json={"dataset": "sys1", "models": ["delayed"], "mode": "rolling"},
    )
    assert unknown.status_code == 422


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({"key": "go", "expression": "a*t"}, "invalid_name"),
        ({"key": "X", "expression": "a*t"}, "invalid_name"),
        ({"key": "evil", "expression": "__import__('os').getcwd()"}, "invalid_formula"),
        ({"key": "noparam", "expression": "t"}, "invalid_formula"),
    ],
)
def test_malformed_input(client_with_data: TestClient, payload, code):
    response = client_with_data.post("/custom-models/check", json=payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code


def test_refused_model_is_not_saved(client_with_data: TestClient, monkeypatch):
    from reliabilitylab.validation.admission import AdmissionReport, Check

    from reliabilitylab_api import main

    report = AdmissionReport("X", (Check("mean", "均值函数", False, "出现下降"),))
    monkeypatch.setattr(main, "check_formula", lambda *args: report)
    response = client_with_data.post("/custom-models", json=GOOD)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "not_admitted"
    assert "出现下降" in response.json()["error"]["message"]
    assert client_with_data.get("/custom-models").json() == []
