"""The number-check route shares experiment detail scope and reports typed errors."""

import pytest
from fastapi.testclient import TestClient
from reliabilitylab.decision.numbercheck import check_numbers
from test_api import NTDS


def test_experiment_number_check_matches_persisted_detail(client_with_data: TestClient):
    created = client_with_data.post("/experiments", json={**NTDS, "models": ["go"]})
    assert created.status_code == 201, created.text
    endpoint = f"/experiments/{created.json()['id']}"
    detail = client_with_data.get(endpoint).json()
    text = "T7.14 对照：拟合 a 为 33.9935，训练 26 点，结果 888888。"
    checked = client_with_data.post(f"{endpoint}/check-text", json={"text": text})
    assert checked.status_code == 200, checked.text
    payload = checked.json()
    expected = check_numbers(text, detail)
    assert [row["text"] for row in payload["matches"]] == ["33.9935", "26", "888888"]
    assert [row["source"] for row in payload["matches"]] == [
        row.source for row in expected.matches
    ]
    assert payload["matches"][0]["source"] == "$.runs[0].params.a"
    assert payload["n_matched"] == 2
    assert payload["n_unmatched"] == 1
    assert payload["n_weak"] == 1


@pytest.mark.parametrize(
    ("experiment_id", "payload", "status", "code"),
    [
        (98765, {"text": "26"}, 404, "unknown_experiment"),
        (98765, {"text": "时" * 200_001}, 422, "text_too_long"),
        (98765, {"text": None}, 422, "invalid_check_text"),
    ],
)
def test_number_check_errors(client: TestClient, experiment_id, payload, status, code):
    response = client.post(f"/experiments/{experiment_id}/check-text", json=payload)
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code
