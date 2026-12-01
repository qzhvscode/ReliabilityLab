"""Training-only advice for built-in and explicitly supplied formula models."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

from reliabilitylab.data.contracts import EventData, GroupedData, from_failure_times, from_grouped
from reliabilitylab.decision.insights import TIE
from reliabilitylab.models.base import FitConfig, FitStatus, PredStatus, ReliabilityModel
from reliabilitylab.models.formula import FormulaError, formula_model, structure_issue
from reliabilitylab.models.nhpp import NHPP
from reliabilitylab.models.registry import builtin_registry
from reliabilitylab.solvers import default_fit_config
from reliabilitylab.validation.admission import AdmissionReport, admit
from reliabilitylab.validation.recommend import GROUPED_ALLOWED, recommend
from reliabilitylab.validation.rolling import RollingSpec, run_rolling

BUILTIN_FEATURES = frozenset({"s_shaped"})
VALIDATION_FRACTION = 0.2
MIN_COMMON_POINTS = 5


@dataclass(frozen=True)
class ModelScore:
    """A training fit and one-step MAE on the common validation points."""

    key: str
    fit_status: str
    n_common: int = 0
    mae: float | None = None
    reason: str | None = None


@dataclass(frozen=True)
class FitAssessment:
    """Rule-based sufficiency result and the information safe to send to a provider."""

    adequate: bool
    reasons: tuple[str, ...]
    n_train: int
    n_validation: int
    evaluation_target: str
    trend: str
    recommendation: tuple[str, ...]
    builtins: tuple[ModelScore, ...]


@dataclass(frozen=True)
class CandidateFormula:
    """A catalog or AI proposal. Keys are server-assigned, without registration."""

    key: str
    expression: str


@dataclass(frozen=True)
class CandidateResult:
    """The first failed step, or the score and rank for an admitted candidate."""

    key: str
    step: str
    reason: str | None = None
    admission: AdmissionReport | None = None
    score: ModelScore | None = None
    rank: int | None = None


def _prefix(data: EventData | GroupedData, count: int) -> EventData | GroupedData:
    # No source notes, full-data preprocessing log, or future censor time.
    if isinstance(data, EventData):
        return from_failure_times(data.times[:count], unit=data.unit)
    return from_grouped(data.edges[: count + 1], data.counts[:count], unit=data.unit)


def advice_training_data(data: EventData | GroupedData, n_train: int) -> EventData | GroupedData:
    """Copy only the observed events or complete groups before the holdout boundary."""
    available = data.n if isinstance(data, EventData) else len(data.counts)
    if isinstance(n_train, bool) or not isinstance(n_train, int) or not 2 <= n_train < available:
        raise ValueError("n_train 至少为 2，且必须保留外部测试段")
    return _prefix(data, n_train)


def _evaluate(
    factory: Callable[[], ReliabilityModel],
    data: EventData | GroupedData,
    start: int,
    config: FitConfig,
) -> tuple[ModelScore, dict[int, float]]:
    model = factory()
    try:
        fit = model.fit(data, config)
    except (ValueError, ArithmeticError) as exc:
        return ModelScore(model.name, FitStatus.FAILED.value, reason=str(exc)), {}
    score = ModelScore(model.name, fit.status.value, reason="；".join(fit.warnings) or None)
    ready = model._prediction_ready() if isinstance(model, NHPP) else fit.status is FitStatus.OK
    if not ready:
        return score, {}
    if isinstance(data, EventData):
        first_usable = next(i + 1 for i, time in enumerate(data.times) if time > 0)
        forecast_start = max(start, first_usable)
        if forecast_start >= data.n:
            return score, {}
        run = run_rolling(factory, data, RollingSpec(start=forecast_start), config)
        return score, {
            point.i: point.forecast.point
            for point in run.points
            if point.forecast.status is PredStatus.OK and point.forecast.point is not None
        }
    assert isinstance(model, NHPP)
    predicted = {}
    for i in range(start, len(data.counts)):
        history = _prefix(data, i)
        try:
            model.fit(history, config)
            if not model._prediction_ready():
                continue
            mean = model.mean_value(float(data.edges[i + 1])) - model.mean_value(
                float(data.edges[i])
            )
        except (ValueError, ArithmeticError):
            continue
        if math.isfinite(mean) and mean >= 0:
            predicted[i] = mean
    return score, predicted


def _common_scores(
    actual: Sequence[float],
    forecasts: Mapping[str, dict[int, float]],
    scores: Sequence[ModelScore],
) -> dict[str, ModelScore]:
    nonempty = [set(values) for values in forecasts.values() if values]
    common = sorted(set.intersection(*nonempty)) if nonempty else []
    result = {}
    for score in scores:
        points = forecasts[score.key]
        if points and common:
            error = math.fsum(abs(actual[i] - points[i]) for i in common) / len(common)
            score = replace(score, n_common=len(common), mae=float(error))
        result[score.key] = score
    return result


@dataclass(frozen=True)
class PreparedAdvice:
    """Training-only state reused after collecting candidates from the provider."""

    assessment: FitAssessment
    data: EventData | GroupedData
    start: int
    seed: int
    forecasts: Mapping[str, dict[int, float]]


def prepare_model_advice(
    data: EventData | GroupedData,
    n_train: int,
    *,
    tags: Sequence[str] = (),
    seed: int = 0,
) -> PreparedAdvice:
    """Fit and assess built-ins using only the observed training prefix."""
    train = advice_training_data(data, n_train)
    config = default_fit_config(seed)
    start = n_train - math.ceil(n_train * VALIDATION_FRACTION)
    actual = train.intervals.tolist() if isinstance(train, EventData) else train.counts.tolist()
    grouped = isinstance(train, GroupedData)
    h2 = recommend(train, config=config, scope="training_segment")
    recommended = tuple(item.model for item in h2.recommended)
    forecasts = {}
    builtins = []
    for key, factory in builtin_registry().items():
        if grouped and key.upper() not in GROUPED_ALLOWED:
            continue
        score, points = _evaluate(factory, train, start, config)
        builtins.append(score)
        forecasts[score.key] = points
    reasons = []
    if not any(
        item.key in recommended and item.fit_status == FitStatus.OK.value for item in builtins
    ):
        reasons.append("H2 建议的内置模型均未成功拟合")
    uncovered = sorted(set(tags) - BUILTIN_FEATURES)
    if uncovered:
        reasons.append("内置模型的假设未覆盖：" + "、".join(uncovered))
    assessment = FitAssessment(
        not reasons,
        tuple(reasons or ["至少一个 H2 推荐的内置模型拟合成功，且覆盖所选特征"]),
        n_train,
        n_train - start,
        "interval_failure_count" if grouped else "failure_interval",
        h2.trend.category.value,
        recommended,
        tuple(_common_scores(actual, forecasts, builtins).values()),
    )
    return PreparedAdvice(assessment, train, start, seed, forecasts)


def rank_model_candidates(
    prepared: PreparedAdvice,
    candidates: Sequence[CandidateFormula],
    *,
    on_candidate: Callable[[int, int], None] | None = None,
) -> tuple[FitAssessment, tuple[CandidateResult, ...]]:
    """Validate proposals by formula, fit and training-validated common-point score."""
    train = prepared.data
    config = default_fit_config(prepared.seed)
    actual = train.intervals.tolist() if isinstance(train, EventData) else train.counts.tolist()
    forecasts = dict(prepared.forecasts)
    builtins = prepared.assessment.builtins
    keys = set(forecasts)
    proposals = []
    for index, candidate in enumerate(candidates, 1):
        if on_candidate is not None:
            on_candidate(index - 1, len(candidates))
        try:
            factory = formula_model(candidate.key, candidate.expression)
        except FormulaError as exc:
            proposals.append(CandidateResult(candidate.key, "parse", str(exc)))
            continue
        if factory.name in keys:
            proposals.append(CandidateResult(candidate.key, "structure", "候选键重复"))
            continue
        keys.add(factory.name)
        issue = structure_issue(factory.formula)
        if issue:
            proposals.append(CandidateResult(candidate.key, "structure", issue))
            continue
        admission = admit(factory)
        if not admission.admitted:
            reason = "；".join(
                check.detail or check.title for check in admission.checks if not check.passed
            )
            proposals.append(CandidateResult(candidate.key, "admission", reason, admission))
            continue
        score, points = _evaluate(factory, train, prepared.start, config)
        forecasts[score.key] = points
        if score.fit_status != FitStatus.OK.value:
            proposals.append(
                CandidateResult(
                    candidate.key, "fit", score.reason or score.fit_status, admission, score
                )
            )
        else:
            proposals.append(
                CandidateResult(candidate.key, "score", admission=admission, score=score)
            )

    if on_candidate is not None:
        on_candidate(len(candidates), len(candidates))
    unscored_builtins = [replace(item, n_common=0, mae=None) for item in builtins]
    scores = _common_scores(
        actual, forecasts, [*unscored_builtins, *(item.score for item in proposals if item.score)]
    )
    ranked = sorted(
        (
            item
            for item in proposals
            if item.step == "score"
            and scores[item.score.key].mae is not None
            and scores[item.score.key].n_common >= MIN_COMMON_POINTS
        ),
        key=lambda item: (scores[item.score.key].mae, item.key),
    )
    ranks = {}
    group_min = None
    for position, item in enumerate(ranked, 1):
        mae = scores[item.score.key].mae
        if group_min is None or mae > group_min * (1 + TIE):
            group_min = mae
            rank = position
        ranks[item.key] = rank
    proposals = [
        replace(
            item,
            score=scores[item.score.key],
            rank=ranks.get(item.key),
            reason=f"共同评分点 {scores[item.score.key].n_common} 个，需至少 {MIN_COMMON_POINTS} 个"
            if item.step == "score" and item.key not in ranks
            else item.reason,
        )
        if item.score
        else item
        for item in proposals
    ]
    return replace(
        prepared.assessment, builtins=tuple(scores[item.key] for item in builtins)
    ), tuple(proposals)


def evaluate_model_advice(
    data: EventData | GroupedData,
    n_train: int,
    candidates: Sequence[CandidateFormula] = (),
    *,
    tags: Sequence[str] = (),
    seed: int = 0,
) -> tuple[FitAssessment, tuple[CandidateResult, ...]]:
    """Convenience entry point for deterministic offline model advice."""
    return rank_model_candidates(
        prepare_model_advice(data, n_train, tags=tags, seed=seed), candidates
    )
