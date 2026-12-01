"""CRUD, fixed targets, and the exported reading use the real endpoints."""

import pytest


def test_annotations_and_export(client_with_data):
    client = client_with_data
    response = client.post(
        "/experiments",
        json={
            "dataset": "ntds",
            "models": ["go", "mo"],
            "mode": "holdout",
            "n_train": 26,
            "n_test": 5,
        },
    )
    assert response.status_code == 201
    experiment = response.json()["id"]
    target = dict(
        page="experiment",
        chart="prediction",
        object_kind="experiment",
        object_id=str(experiment),
    )
    original = client.get(f"/experiments/{experiment}").json()
    assert client.get("/annotations", params=target).json() == []
    created = client.post("/annotations", json={**target, "body": "核对预测"})
    assert created.status_code == 201
    note = created.json()
    assert client.get("/annotations", params=target).json() == [note]
    path = f"/annotations/{note['id']}"
    assert client.patch(path, json={"body": "本人文字"}).json()["body"] == "本人文字"

    talk = client.get(
        "/export/talk", params={"dataset": "ntds", "experiment": experiment}
    )
    assert talk.status_code == 200
    assert talk.headers["content-type"].startswith("text/markdown")
    assert (
        'attachment; filename="reliabilitylab-talk.md"'
        == talk.headers["content-disposition"]
    )
    assert talk.text.index("## 数据 ·") < talk.text.index("## 实验 ·")
    assert "### 本人批注\n\n> 本人文字" in talk.text
    for scope in ("/datasets/ntds", f"/experiments/{experiment}"):
        for finding in client.get(scope + "/insights").json()["findings"]:
            assert finding["statement"] in talk.text
    assert client.get(f"/experiments/{experiment}").json() == original
    assert client.delete(path).status_code == 204
    assert client.get("/annotations", params=target).json() == []
    for response in (client.delete(path), client.patch(path, json={"body": "x"})):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "unknown_annotation"


@pytest.mark.parametrize(
    ("page", "chart", "kind", "key", "status", "code"),
    [
        ("dataset", "cumulative", "dataset", "missing", 404, "unknown_dataset"),
        ("experiment", "fit", "experiment", "42", 404, "unknown_experiment"),
        ("other", "fit", "experiment", "42", 422, "invalid_annotation"),
        ("dataset", "custom", "dataset", "ntds", 422, "invalid_annotation"),
        ("dataset", "fit", "dataset", "ntds", 422, "invalid_annotation"),
    ],
)
def test_create_checks_fixed_target(client, page, chart, kind, key, status, code):
    response = client.post(
        "/annotations",
        json={
            "page": page,
            "chart": chart,
            "object_kind": kind,
            "object_id": key,
            "body": "备注",
        },
    )
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


@pytest.mark.parametrize(
    ("params", "status", "code"),
    [
        ({}, 422, "invalid_talk_target"),
        ({"experiment": -1}, 422, "invalid_talk_target"),
        ({"experiment": 42}, 404, "unknown_experiment"),
        ({"dataset": "missing"}, 404, "unknown_dataset"),
    ],
)
def test_export_checks_target(client, params, status, code):
    result = client.get("/export/talk", params=params)
    assert result.status_code == status
    assert result.json()["error"]["code"] == code
