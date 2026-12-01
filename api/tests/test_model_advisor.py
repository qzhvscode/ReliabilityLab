"""Provider and DOI checks run entirely through mock transports."""

import asyncio
import json

import httpx
import pytest
from reliabilitylab.data.contracts import from_failure_times
from reliabilitylab.validation.model_advice import (
    FitAssessment,
    ModelScore,
    PreparedAdvice,
)

from reliabilitylab_api.assistant import AssistantSettings
from reliabilitylab_api.model_advisor import (
    CatalogHint,
    Proposal,
    Reference,
    proposal_constraint_issue,
    request_model_proposals,
    verify_reference,
)


@pytest.fixture
def prepared():
    data = from_failure_times([1, 2, 12345678], unit="days")
    assessment = FitAssessment(
        True,
        (),
        3,
        1,
        "failure_interval",
        "STABLE",
        ("GO",),
        (ModelScore("GO", "ok", 1, 0.125),),
    )
    return PreparedAdvice(assessment, data, 2, 0, {"GO": {2: 12345677}})


@pytest.fixture
def settings():
    return AssistantSettings(_env_file=None, deepseek_api_key="unit-test-only")


def test_proposals_contain_only_training_summary(settings, prepared):
    def reply(request):
        body = json.loads(request.content)
        sent = body["messages"][1]["content"]
        assert "12345678" not in sent and "12345677" not in sent
        assert body["response_format"] == {"type": "json_object"}
        assert '"n_train":3' in sent
        assert '"key":"power"' in sent
        assert sent.endswith("用户需求：\n测试投入变化")
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "candidates": [
                                        {
                                            "label": "模型",
                                            "catalog_key": "power",
                                            "parameters": [],
                                            "assumptions": [],
                                            "rationale": "数值 999999",
                                            "references": [],
                                        },
                                        {"label": "无效候选", "expression": "a*t"},
                                    ]
                                }
                            )
                        }
                    }
                ],
                "usage": {"total_tokens": 96},
            },
        )

    result = asyncio.run(
        request_model_proposals(
            settings,
            prepared,
            [CatalogHint("power", "Power law", ("power_law",))],
            "测试投入变化",
            use_ai=True,
            transport=httpx.MockTransport(reply),
        )
    )
    assert result.status == "ok" and result.usage == {"total_tokens": 96}
    assert result.candidates[0].proposal.catalog_key == "power"
    assert result.candidates[0].rationale_numbers.n_unmatched == 1
    assert result.candidates[1].proposal is None
    assert "parameters" in result.candidates[1].reason


@pytest.mark.parametrize(
    ("upstream", "expected"), [(401, "upstream_error"), (200, "invalid_output")]
)
def test_provider_fallback_does_not_expose_response_body(
    upstream, expected, settings, prepared
):
    def reply(request):
        body = json.loads(request.content)
        assert body["tools"] == [{"type": "deepseek_web_search"}]
        assert "response_format" not in body
        return httpx.Response(upstream, text="unit-test-only")

    result = asyncio.run(
        request_model_proposals(
            settings,
            prepared,
            [],
            "联网",
            use_ai=True,
            web_search=True,
            transport=httpx.MockTransport(reply),
        )
    )
    assert result.status == expected and not result.candidates
    assert "unit-test-only" not in repr(result)


@pytest.mark.parametrize(
    ("http_status", "title", "expected"),
    [
        (200, "Reliability: Growth", "verified"),
        (200, "Different title", "title_mismatch"),
        (404, None, "not_found"),
        (503, None, "unverified"),
    ],
)
def test_reference_sends_only_doi(http_status, title, expected):
    def reply(request):
        assert request.url.host == "api.crossref.org"
        assert request.url.path == "/works/10.1234/example"
        assert not request.url.query
        assert "Authorization" not in request.headers
        assert request.content == b""
        return httpx.Response(http_status, json={"message": {"title": [title]}})

    result = asyncio.run(
        verify_reference(
            Reference(title="Reliability Growth", doi="10.1234/example"),
            transport=httpx.MockTransport(reply),
        )
    )
    assert result == expected


def test_disabled_and_timeout_skip_ai_candidates(settings, prepared):
    def timeout(request):
        raise httpx.ReadTimeout("private", request=request)

    transport = httpx.MockTransport(timeout)
    disabled = asyncio.run(
        request_model_proposals(settings, prepared, [], "", transport=transport)
    )
    assert disabled.status == "disabled" and disabled.sent_context is None
    delayed = asyncio.run(
        request_model_proposals(
            settings,
            prepared,
            [],
            "",
            use_ai=True,
            transport=transport,
        )
    )
    assert delayed.status == "timeout" and delayed.candidates == ()
    assert "private" not in repr(delayed)


def test_ai_formula_with_unsupported_parameter_bounds_is_rejected():
    proposal = Proposal.model_validate(
        {
            "label": "bounded",
            "expression": "a*t",
            "parameters": [
                {"name": "a", "meaning": "rate", "constraints": "0 < a < 1"}
            ],
            "assumptions": [],
            "rationale": "data",
            "references": [],
        }
    )
    assert "无法表达参数 a" in proposal_constraint_issue(proposal, proposal.expression)


def test_catalog_equivalent_ai_is_not_a_separate_recommendation(monkeypatch, settings):
    from reliabilitylab.data.registry import dataset_sha256, load_dataset

    from reliabilitylab_api import model_advisor
    from reliabilitylab_api.schemas import ModelAdviceRequest

    renamed = Proposal.model_validate(
        {
            "label": "Erlang",
            "expression": "A*(1-exp(-(t*beta))*(1+t*beta+(t*beta)^2/2))",
            "parameters": [
                {"name": name, "meaning": name, "constraints": ">0"}
                for name in ("A", "beta")
            ],
            "assumptions": [],
            "rationale": "S 型",
            "references": [],
        }
    )
    explicit = renamed.model_copy(
        update={"expression": None, "catalog_key": "erlang_3"}
    )

    async def fake_provider(*args, **kwargs):
        return model_advisor.ProviderAdvice(
            "ok",
            candidates=(
                model_advisor.ProposalCheck(1, renamed),
                model_advisor.ProposalCheck(2, explicit),
            ),
        )

    monkeypatch.setattr(model_advisor, "request_model_proposals", fake_provider)
    result = asyncio.run(
        model_advisor.evaluate_advice_job(
            settings,
            load_dataset("tohma"),
            dataset_sha256("tohma"),
            ModelAdviceRequest(n_train=83, tags=["s_shaped"], use_ai=True),
            lambda *args: None,
        )
    )
    rows = {row["id"]: row for row in result["candidates"]}
    assert rows["erlang_3"]["rank"] is not None
    for key in ("ai_1", "ai_2"):
        assert rows[key]["equivalent_catalog_key"] == "erlang_3"
        assert rows[key]["rank"] is None and rows[key]["score"] is None
        assert rows[key]["verification"][0]["step"] == "equivalence"


def test_equivalence_rewrites_expm1_without_conflating_distinct_models():
    from reliabilitylab.models.formula import Formula

    catalog = Formula("a*(-expm1(-b*t))+c*(t+expm1(-b*t)/b)")
    equivalent = Formula("q*(1-exp(-k*t))+r*(t-(1-exp(-k*t))/k)")
    different = Formula("q*(1-exp(-k*t))+r*(t-(1-exp(-k*t))/(2*k))")
    assert catalog.equivalence_key() == equivalent.equivalence_key()
    assert catalog.equivalence_key() != different.equivalence_key()
