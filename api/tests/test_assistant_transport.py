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
