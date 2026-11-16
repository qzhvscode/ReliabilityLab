"""H2 recommendation: mapping, confidence, leakage and demotion (R1–R5)."""

import numpy as np
from typer.testing import CliRunner

from reliabilitylab.cli import app
from reliabilitylab.data.contracts import from_failure_times
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.models.base import FitResult, FitStatus
from reliabilitylab.validation import recommend as recommend_module
from reliabilitylab.validation.recommend import recommend, training_slice


def test_sys1_and_tohma_get_different_recommendations():
    """R1: growth data gives GO/MO/JM; grouped S-shaped data gives ISS (+GO)."""
    sys1 = recommend(load_dataset("sys1"), scope="full_data")
    assert sys1.trend.category.value == "GROWTH"
    assert sys1.primary() == ("GO", "MO", "JM")

    tohma = recommend(load_dataset("tohma"), scope="full_data")
    assert tohma.trend.category.value == "S_SHAPED"
    assert tohma.primary() == ("ISS",)
    assert set(tohma.primary()) | set(tohma.secondary()) == {"ISS", "GO"}
    assert sys1.primary() != tohma.primary()


def test_sys1g_is_critical_and_sys3_rejects_bp_for_sample_size():
    """R2: borderline statistic → low confidence; BP needs at least 50 intervals."""
    sys1g = recommend(load_dataset("sys1g"), scope="full_data")
    assert sys1g.trend.category.value == "S_SHAPED"
    assert sys1g.confidence == "low"

    sys3 = recommend(load_dataset("sys3"), scope="full_data")
    rejected = {item.model: " ".join(item.reasons) for item in sys3.not_recommended}
    assert "BP" in rejected
    assert "样本" in rejected["BP"]


def test_stable_and_decay_follow_the_mapping():
    """R3: constant-rate data is STABLE; shortening intervals are DECAY."""
    rng = np.random.default_rng(0)
    stable = from_failure_times(np.cumsum(rng.exponential(1.0, size=120)), unit="hours")
    stable_advice = recommend(stable, scope="full_data")
    assert stable_advice.trend.category.value == "STABLE"
    assert "ARIMA" in stable_advice.primary()
    assert {"JM", "GO", "MO", "ISS"} <= {item.model for item in stable_advice.not_recommended}

    decaying = from_failure_times(np.cumsum(np.geomspace(500.0, 1.0, 40)), unit="hours")
    decay_advice = recommend(decaying, scope="full_data")
    assert decay_advice.trend.category.value == "DECAY"
    assert decay_advice.primary() == ("ARIMA",)
    assert {"JM", "GO", "MO", "ISS"} <= {item.model for item in decay_advice.not_recommended}


def test_recommendation_ignores_the_test_segment():
    """R4: same prefix, different tail → identical recommendation."""
    data = load_dataset("sys1")
    times = np.asarray(data.times, dtype=float)
    cut = 100
    altered = np.concatenate([times[:cut], times[cut - 1] + np.cumsum(times[cut:]) * 7])
    from dataclasses import replace

    meta = replace(data.meta, censored=False)
    first = recommend(
        training_slice(from_failure_times(times, unit=data.unit, meta=meta), cut),
        scope="training_segment",
    )
    second = recommend(
        training_slice(from_failure_times(altered, unit=data.unit, meta=meta), cut),
        scope="training_segment",
    )
    assert first == second
    assert first.scope == "training_segment"
    assert first.n_used == cut


def test_failed_primary_is_demoted_with_its_status(monkeypatch):
    """R5: a NOT_IDENTIFIABLE primary moves to secondary and says why."""
    original = recommend_module._fit

    def failing(name, data, config):
        if name == "GO":
            return FitResult(
                "GO",
                {},
                None,
                float("nan"),
                float("nan"),
                0,
                FitStatus.NOT_IDENTIFIABLE,
                ("测试构造：不可辨识",),
                "",
                0.0,
            )
        return original(name, data, config)

    monkeypatch.setattr(recommend_module, "_fit", failing)
    advice = recommend(load_dataset("sys1"), scope="full_data")
    assert "GO" not in advice.primary()
    demoted = [item for item in advice.recommended if item.model == "GO"]
    assert demoted and demoted[0].role == "secondary"
    assert any("降级" in reason or "not_identifiable" in reason for reason in demoted[0].reasons)
    assert advice.confidence != "high"


def test_no_model_appears_in_both_columns():
    """Regression: BP was listed as both a fallback and a rejected model.

    On sys3 (38 intervals) and NTDS (34) the sample-size rule removed BP from
    ``secondary`` only after it had already been ranked, so the same model showed
    up twice.
    """
    for name in ("sys1", "ntds", "sys3", "tohma", "sys1g"):
        advice = recommend(load_dataset(name), scope="full_data")
        recommended = set(advice.primary()) | set(advice.secondary())
        rejected = {item.model for item in advice.not_recommended}
        assert not recommended & rejected, (name, sorted(recommended & rejected))

    for name in ("sys3", "ntds"):
        advice = recommend(load_dataset(name), scope="full_data")
        recommended = set(advice.primary()) | set(advice.secondary())
        assert "BP" in {item.model for item in advice.not_recommended}
        assert "BP" not in recommended


def test_cli_prints_evidence_and_roles():
    result = CliRunner().invoke(app, ["recommend", "sys1"])
    assert result.exit_code == 0, result.output
    for step in ("1 趋势", "2 印证", "3 数据条件", "4 拟合检查"):
        assert step in result.output
    assert "GO（首选）" in result.output
    assert "置信度: 高" in result.output


def test_aic_table_holds_only_comparable_likelihoods():
    """F1: sys1 ranks JM/GO/MO/ISS; ARIMA is not in the AIC table."""
    advice = recommend(load_dataset("sys1"), scope="full_data")
    models = [row.model for row in advice.aic]
    assert set(models) <= {"JM", "GO", "MO", "ISS"}
    assert "ARIMA" not in models
    assert models == ["MO", "JM", "GO", "ISS"]
    assert advice.aic[0].aic < advice.aic[-1].aic


def test_arima_is_recommended_but_excluded_from_aic():
    """F2: ARIMA stays a fallback with its fit status and an explicit note."""
    advice = recommend(load_dataset("sys1"), scope="full_data")
    arima = [item for item in advice.recommended if item.model == "ARIMA"]
    assert arima and arima[0].role == "secondary"
    assert any("拟合状态" in reason for reason in arima[0].reasons)
    assert any("未参与 AIC 排序" in note for note in advice.notes)
    step4 = next(item for item in advice.evidence if item.step.startswith("4"))
    assert "不参与 AIC 比较" in step4.finding


def test_stable_data_has_no_comparable_aic():
    """F3: a stable trend keeps ARIMA/GM11 but reports an empty AIC table."""
    advice = recommend(load_dataset("ss2"), scope="full_data")
    assert advice.aic == ()
    assert advice.primary() == ("ARIMA", "GM11")
    step4 = next(item for item in advice.evidence if item.step.startswith("4"))
    assert "没有可比较的似然模型" in step4.finding
    assert "ARIMA 拟合状态" in step4.finding


def test_grouped_aic_holds_go_and_iss_only():
    """F4: grouped likelihoods are comparable between GO and ISS."""
    advice = recommend(load_dataset("tohma"), scope="full_data")
    assert {row.model for row in advice.aic} == {"GO", "ISS"}


def test_arima_demotion_still_works(monkeypatch):
    """F5: a failed ARIMA fit demotes it instead of disappearing silently."""
    from reliabilitylab.models.base import FitResult, FitStatus

    original = recommend_module._fit

    def failing(name, data, config):
        if name == "ARIMA":
            return FitResult(
                "ARIMA",
                {},
                None,
                float("nan"),
                float("nan"),
                data.n,
                FitStatus.FAILED,
                ("构造：拟合失败",),
                "",
                0.0,
            )
        return original(name, data, config)

    monkeypatch.setattr(recommend_module, "_fit", failing)
    advice = recommend(load_dataset("ss2"), scope="full_data")
    assert "ARIMA" not in advice.primary()
    demoted = [item for item in advice.recommended if item.model == "ARIMA"]
    assert demoted and demoted[0].role == "secondary"
    assert any("降级" in reason or "failed" in reason for reason in demoted[0].reasons)
    assert advice.aic == ()
