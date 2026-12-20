"""DeepSeek client tests with no live requests."""

import asyncio
import json

import httpx
import pytest

from reliabilitylab_api.assistant import (
    AssistantError,
    AssistantSettings,
    ask_deepseek,
    build_context,
    metric_rankings,
)

KEY = "unit-test-placeholder"


def settings(key=KEY):
    return AssistantSettings(
        _env_file=None,
        deepseek_api_key=key,
        deepseek_base_url="https://example.test",
        deepseek_model="deepseek-flash",
    )


def test_request_contains_only_summary_and_checks_the_answer(caplog):
    context, truncated = build_context(
        runs=[
            {
                "model": "GO",
                "params": {"a": 33.9935},
                "raw_intervals": [755443],
                "predictions": [{"actual": 755443}],
            }
        ],
        rankings=[],
        findings=[],
    )

    def handle(request: httpx.Request):
        assert request.url.path == "/chat/completions"
        body = json.loads(request.content)
        assert body["model"] == "deepseek-flash"
        assert context in body["messages"][1]["content"]
        assert "755443" not in request.content.decode()
        assert request.headers["Authorization"] == "Bearer " + KEY
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": "参数 33.9935，概数 34，另有 755443。"}}
                ],
                "usage": {
                    "prompt_tokens": 60,
                    "completion_tokens": 15,
                    "total_tokens": 75,
                },
            },
        )

    reply = asyncio.run(
        ask_deepseek(
            settings(),
            "说明参数",
            context,
            truncated,
            transport=httpx.MockTransport(handle),
        )
    )
    assert reply.sent_context == context
    assert reply.usage["total_tokens"] == 75
    assert reply.checked.n_weak == 1 and reply.checked.n_unmatched == 1
    assert reply.checked.matches[0].source == "$.runs[0].params.a"
    assert KEY not in caplog.text and KEY not in repr(reply)


def test_context_cap_uses_complete_rows_and_reproduces():
    kwargs = {
        "runs": [{"model": "GO", "params": {"a": 33.9935}}],
        "rankings": [],
        "findings": [{"statement": "诊断" * 200}],
        "max_bytes": 250,
    }
    context, truncated = build_context(**kwargs)
    assert truncated and len(context.encode("utf-8")) <= 250
    assert json.loads(context)["findings"] == []
    assert build_context(**kwargs) == (context, truncated)


@pytest.mark.parametrize(
    ("status", "response", "code"),
    [
        (401, {"message": KEY}, "assistant_upstream"),
        (500, {"message": KEY}, "assistant_upstream"),
        (200, {"choices": [{"message": {"content": "  "}}]}, "assistant_empty_answer"),
    ],
)
def test_failures_expose_status_with_no_provider_body(status, response, code, caplog):
    transport = httpx.MockTransport(lambda _: httpx.Response(status, json=response))
    with pytest.raises(AssistantError) as exc:
        asyncio.run(ask_deepseek(settings(), "问", "{}", False, transport=transport))
    assert (exc.value.status, exc.value.code, exc.value.upstream_status) == (
        502,
        code,
        status,
    )
    assert KEY not in str(exc.value) and KEY not in caplog.text


def test_disabled_and_timeout_are_distinct():
    def timeout(request):
        raise httpx.ReadTimeout("timeout", request=request)

    transport = httpx.MockTransport(timeout)
    for key, expected in (
        ("", (503, "assistant_disabled")),
        (KEY, (504, "assistant_timeout")),
    ):
        with pytest.raises(AssistantError) as exc:
            asyncio.run(
                ask_deepseek(settings(key), "问", "{}", False, transport=transport)
            )
        assert (exc.value.status, exc.value.code) == expected


def test_history_precedes_the_question_and_is_not_a_number_source():
    """Earlier turns are sent in order but cannot vouch for a number."""
    context, truncated = build_context(
        runs=[{"model": "GO", "params": {"a": 33.9935}}], rankings=[], findings=[]
    )
    history = [
        {"role": "user", "content": "a 是多少？"},
        {"role": "assistant", "content": "a 是 755443。"},
    ]

    def handle(request: httpx.Request):
        messages = json.loads(request.content)["messages"]
        assert [row["role"] for row in messages] == [
            "system",
            "user",
            "assistant",
            "user",
        ]
        assert messages[1:3] == history
        assert context in messages[3]["content"] and "再解释" in messages[3]["content"]
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "仍是 755443。"}}]}
        )

    reply = asyncio.run(
        ask_deepseek(
            settings(),
            "再解释",
            context,
            truncated,
            history=history,
            transport=httpx.MockTransport(handle),
        )
    )
    assert reply.checked.n_unmatched == 1


def test_each_metric_has_its_own_order():
    """MAE and RMSE can disagree; R2 is better when larger; missing values drop out."""
    rows = [
        {"model": "MO", "metrics": {"mae": 764.1, "rmse": 1272.1, "r2": 0.036}},
        {"model": "GO", "metrics": {"mae": 896.0, "rmse": 1269.7, "r2": 0.040}},
        {"model": "ISS", "metrics": {"mae": 896.1, "rmse": 1269.8, "r2": 0.039}},
        {"model": "BP", "metrics": {"mae": 2004.2, "rmse": None, "r2": -19.9}},
    ]
    result = {row["metric"].split()[-1]: row for row in metric_rankings(rows)}
    assert result["MAE"]["best_models"] == ["MO"]
    assert result["RMSE"]["best_models"] == ["GO", "ISS"]

    def order(metric):
        return [row["model"] for row in result[metric]["best_to_worst"]]

    assert order("RMSE") == [
        "GO",
        "ISS",
        "MO",
    ]
    assert order("R²") == [
        "GO",
        "ISS",
        "MO",
        "BP",
    ]
    assert "AE" not in result


def test_findings_are_kept_before_chart_points():
    """System conclusions must survive when chart coordinates exceed the budget."""
    context, truncated = build_context(
        runs=[],
        rankings=[],
        findings=[{"statement": "MO 的误差最小"}],
        sections={"points": [{"values": list(range(200))}]},
        max_bytes=300,
    )
    body = json.loads(context)
    assert truncated and body["points"] == []
    assert body["findings"] == [{"statement": "MO 的误差最小"}]
