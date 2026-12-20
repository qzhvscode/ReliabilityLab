"""Assistant route checks using only an in-process mock provider."""

import json

import httpx

from reliabilitylab_api import main
from reliabilitylab_api.assistant import AssistantSettings, ask_deepseek

KEY = "assistant-api-test-placeholder"


def configure(client, key):
    client.app.dependency_overrides[main.assistant_settings] = lambda: (
        AssistantSettings(
            _env_file=None,
            deepseek_api_key=key,
            deepseek_base_url="https://example.test",
            deepseek_model="deepseek-flash",
        )
    )


def test_disabled_status_and_request(client):
    configure(client, "")
    assert client.get("/assistant/status").json() == {
        "configured": False,
        "model": "deepseek-flash",
    }
    response = client.post("/experiments/1/assistant", json={"question": "解释"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "assistant_disabled"


def test_experiment_summary_round_trip(client_with_data, monkeypatch, caplog):
    configure(client_with_data, KEY)
    assert client_with_data.get("/assistant/status").json()["configured"] is True
    run = client_with_data.post(
        "/experiments",
        json={
            "dataset": "ntds",
            "models": ["go"],
            "mode": "holdout",
            "n_train": 26,
            "n_test": 5,
        },
    )
    assert run.status_code == 201, run.text
    url = f"/experiments/{run.json()['id']}/assistant"
    incoming = []

    def respond(request):
        incoming.append(json.loads(request.content))
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "数值 987654321。"}}]}
        )

    async def ask(settings, question, context, truncated, *, history=()):
        return await ask_deepseek(
            settings,
            question,
            context,
            truncated,
            transport=httpx.MockTransport(respond),
        )

    monkeypatch.setattr(main, "ask_deepseek", ask)
    assert client_with_data.post(url, json={"question": " "}).status_code == 422
    assert client_with_data.post(url, json={"question": "问" * 501}).status_code == 422
    assert (
        client_with_data.post(
            "/experiments/999999/assistant", json={"question": "解释"}
        ).status_code
        == 404
    )
    response = client_with_data.post(url, json={"question": "解释图1"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["checked"]["n_unmatched"] == 1
    assert len(incoming) == 1
    assert result["sent_context"] in incoming[0]["messages"][1]["content"]
    context = json.loads(result["sent_context"])
    assert context["runs"][0]["params"]
    assert context["rankings"]
    assert context["figures"][0]["label"] == "图 1"
    assert context["fit_curves"][0]["n_total"] == 200
    assert len(context["fit_curves"][0]["points"]) == 200
    assert context["point_forecasts"][0]["n_total"] == 5
    assert "实测间隔" not in context["point_forecasts"][0]["columns"]
    assert context["observation_series"] == []
    for forbidden in ("predictions", "observations", "curve", "indices"):
        assert f'"{forbidden}"' not in result["sent_context"]
    assert KEY not in response.text and KEY not in caplog.text
    response = client_with_data.post(
        url,
        json={
            "question": "解释图1和结论卡",
            "include_observations": True,
            "conclusion": {"model": "go", "mission": 7},
        },
    )
    assert response.status_code == 200, response.text
    context = json.loads(response.json()["sent_context"])
    expected = client_with_data.get("/datasets/ntds/observations").json()["events"]
    assert context["observation_series"][0]["points"] == [
        [row["index"], row["time"], row["interval"]] for row in expected
    ]
    assert "实测间隔" in context["point_forecasts"][0]["columns"]
    assert context["conclusions"][0]["result"]["mission"] == 7
