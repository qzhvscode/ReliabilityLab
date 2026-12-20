"""Pydantic request and response models for the REST contract.

All numeric fields that may be undefined or non-finite are typed as optional and
filled with ``None``; the accompanying status string remains authoritative.
"""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class RequestModel(BaseModel):
    """Reject unknown fields so contract drift is visible instead of silent."""

    model_config = ConfigDict(extra="forbid")


MAX_CHECK_TEXT_LENGTH = 200_000


class NumberCheckRequest(RequestModel):
    """Text to compare to the experiment's structured results."""

    text: str = Field(max_length=MAX_CHECK_TEXT_LENGTH)


class NumberCheckMatch(BaseModel):
    """The source path and precision of one numeric text span."""

    text: str
    start: int = Field(description="从零开始的 Unicode 码点偏移。")
    end: int = Field(description="结束 Unicode 码点偏移，不含该位置。")
    significant_digits: int
    source: str | None = Field(description="首个匹配字段路径，未匹配时为 null。")
    weak: bool = Field(description="有效数字为一至两位。即使匹配也不算证实。")


class NumberCheck(BaseModel):
    """Results for each occurrence, including the number of weak matches."""

    matches: list[NumberCheckMatch]
    n_matched: int
    n_unmatched: int
    n_weak: int = Field(description="已匹配数字中的弱匹配个数。")
    limitation: str


class HealthResponse(BaseModel):
    """Service and database readiness, without hiding a degraded database."""

    status: Literal["ok", "degraded"]
    database: Literal["ok", "unavailable"]
    detail: str | None = None


class DatasetSummary(BaseModel):
    """One row of the dataset list."""

    name: str
    data_kind: str
    unit: str
    n_failures: int
    censored: bool
    trend: str
    recommended_families: list[str]
    source: Literal["builtin", "upload"] = Field(
        ...,
        description=(
            "builtin 为随仓库发布的数据集，upload 为经 POST /datasets 上传的数据集。"
        ),
    )


class LaplacePoint(BaseModel):
    """Rolling Laplace statistic at history length k."""

    k: int
    u: float | None


class TrendInfo(BaseModel):
    """Heuristic trend verdict and the evidence behind it."""

    category: str
    reasons: list[str]
    recommended_families: list[str]
    threshold: float
    peak_u: float | None = None
    peak_k: int | None = None
    segment_u: float | None = None


class DatasetDetail(BaseModel):
    """Dataset metadata plus the exploratory summary used by the workbench."""

    name: str
    data_kind: str
    unit: str
    n: int
    censored: bool
    mean: float | None
    median: float | None
    cv: float | None
    outlier_count: int | None
    zero_indices: list[int]
    divisible_by_60: float | None
    trend: TrendInfo
    laplace: list[LaplacePoint]
    running_mean: list[float | None] | None
    source: Literal["builtin", "upload"] = Field(
        ...,
        description=(
            "builtin 为随仓库发布的数据集，upload 为经 POST /datasets 上传的数据集。"
        ),
    )


class ModelInfo(BaseModel):
    """Registered model and its model card."""

    key: str
    name: str
    full_name: str
    family: str
    assumptions: list[str]
    formulas: dict[str, str]
    params: dict[str, str]
    supports_grouped: bool | None = None


class RollingSpecIn(RequestModel):
    """Rolling window request; omitted values follow the core defaults."""

    start: int | None = Field(
        None, ge=1, description="初始历史长度，默认 max(ceil(n/2), 20)"
    )
    refit_every: int = Field(1, ge=1, description="每隔多少步重新拟合")
    end: int | None = Field(None, ge=1, description="最后一个预测的失效序号，默认 n")


class ExperimentRequest(RequestModel):
    """Experiment specification for a synchronous or background run."""

    dataset: str = Field(..., description="注册表中的数据集名称")
    models: list[str] = Field(..., min_length=1, description="模型键，例如 jm、go、iss")
    mode: Literal["holdout", "rolling"] = Field(
        ..., description="时间顺序留出或滚动一步评测"
    )
    n_train: int | None = Field(None, ge=1, description="holdout 的训练点数")
    n_test: int | None = Field(None, ge=1, description="holdout 的测试点数")
    rolling: RollingSpecIn | None = Field(None, description="rolling 模式参数")
    tune: bool = Field(False, description="是否在初始训练段内寻优 BP / SVR")
    seed: int = Field(0, description="实验记录及模型随机种子")
    holdout_mode: Literal["conditional", "multistep"] = Field(
        "conditional", description="holdout 的预测口径"
    )


class ExperimentSummary(BaseModel):
    """Compact experiment record for lists and creation responses."""

    id: int
    dataset: str
    mode: str
    status: str
    seed: int
    git_commit: str | None
    started_at: datetime
    finished_at: datetime


class ExperimentCreated(ExperimentSummary):
    """Creation response with the number of persisted model runs."""

    n_models: int


class JobOut(BaseModel):
    """A background experiment; ``done`` / ``total`` count forecast steps."""

    id: str
    dataset: str
    mode: str
    models: list[str]
    status: Literal["queued", "running", "saving", "done", "failed", "cancelled"]
    done: int
    total: int | None
    model: str | None = Field(description="正在运行的模型")
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    experiment_id: int | None = Field(description="完成后才有")
    error: str | None
    cancel_requested: bool


class MetricValue(BaseModel):
    """One metric under one scoring scope."""

    value: float | None
    n_used: int
    n_total: int
    n_missing_pred: int
    n_ae_undefined: int


class RunDetail(BaseModel):
    """Persisted fit outcome and metrics for one model."""

    model: str
    status: str
    params: dict[str, float | None]
    std_err: dict[str, float | None] | None
    log_lik: float | None
    aic: float | None
    elapsed_s: float | None
    warnings: list[str]
    solver: str
    n_obs: int
    tuning: dict[str, Any]
    metrics: dict[str, dict[str, MetricValue]]
    n_predictions: int
    curve: "Curve | None" = Field(
        ...,
        description=(
            "有均值函数的模型返回 200 个点，覆盖 [0, 1.2×观测截止时间]；"
            "来源与时间轴见 Curve。无解析均值函数时返回 null，原因写在 curve_note。"
        ),
    )
    curve_note: str | None = Field(..., description="没有解析均值函数时的说明")


class ExperimentDetail(ExperimentSummary):
    """Full experiment record, including per-model metrics and common points."""

    dataset_sha256: str
    spec: dict[str, Any]
    common: dict[str, Any] | None
    runs: list[RunDetail]


class PredictionOut(BaseModel):
    """One persisted point forecast; status explains any missing value."""

    model: str
    index: int
    actual: float
    point: float | None
    median: float | None
    mean: float | None
    status: str
    basis: str
    reason: str
    refitted: bool | None
    fit_status: str | None


class EventObservation(BaseModel):
    """One failure event: index, cumulative time and the interval it closes."""

    index: int
    time: float
    interval: float


class GroupObservation(BaseModel):
    """One grouping interval and its failure count."""

    index: int
    t_start: float
    t_end: float
    count: int


class Observations(BaseModel):
    """Plot-ready observations; exactly one of events and groups is non-null.

    ``end_time`` is only present for right-censored data. Values are returned as
    stored, without smoothing or padding.
    """

    dataset: str
    data_kind: str
    unit: str
    end_time: float | None
    events: list[EventObservation] | None
    groups: list[GroupObservation] | None


ErrorCode = Literal[
    "invalid_name",
    "duplicate_name",
    "file_too_large",
    "too_many_rows",
    "invalid_encoding",
    "empty_file",
    "invalid_number",
    "negative_value",
    "non_monotonic_times",
    "missing_end_time",
    "unsupported_data_kind",
    "unknown_dataset",
    "storage_error",
    "unknown_experiment",
    "unsupported_model",
    "not_applicable",
    "invalid_parameter",
    "not_rolling",
    "prequential_unavailable",
    "fit_not_ok",
    "invalid_formula",
    "not_admitted",
    "unknown_model",
]


class ErrorDetail(BaseModel):
    """Machine-readable failure reason plus a user-facing message."""

    code: ErrorCode = Field(
        ...,
        description="机器可判别的错误码；前端分支用它，展示用 message。",
    )
    message: str = Field(
        ..., description="面向用户的可读原因，直接展示，不再拼接英文前缀。"
    )
    field: str | None = Field(
        ..., description="出错的字段名（如 name、file、end_time）；整体失败时为 null。"
    )
    detail: str | None = Field(
        ...,
        description="核心库给出的原始原因（如第几行、哪个值），便于排查；可为 null。",
    )


class ErrorResponse(BaseModel):
    """Fixed failure envelope for uploads, dataset and page endpoints."""

    error: ErrorDetail


class MeanTest(BaseModel):
    """Arithmetic-mean corroboration: direction, relative change and consistency."""

    direction: Literal["increasing", "decreasing", "flat", "undefined"]
    relative_change: float | None
    consistent: bool | None
    note: str


class RecommendedModel(BaseModel):
    """A model the evidence supports, with the role it plays."""

    model: str
    role: Literal["primary", "secondary"]
    reasons: list[str]


class RejectedModel(BaseModel):
    """A model the evidence rules out, with the reason."""

    model: str
    reasons: list[str]


class RecommendationEvidence(BaseModel):
    """One of the four reasoning steps, quoted as it was decided."""

    step: str
    title: str
    finding: str
    conclusion: str


class AicRow(BaseModel):
    """AIC of a likelihood model on the same data; supporting evidence only."""

    model: str
    status: str
    aic: float | None
    log_lik: float | None


class Recommendation(BaseModel):
    """Four-step model recommendation computed on the full data (exploratory).

    ``GET /datasets/{name}/recommendation`` always returns ``scope = full_data``;
    ``training_segment`` only appears in reports and internal ``rlab run`` results.
    """

    dataset: str
    scope: Literal["full_data", "training_segment"]
    n_used: int
    trend: TrendInfo
    mean_test: MeanTest
    confidence: Literal["high", "medium", "low", "none"]
    recommended: list[RecommendedModel]
    not_recommended: list[RejectedModel]
    evidence: list[RecommendationEvidence]
    aic: list[AicRow]
    notes: list[str] = Field(
        ...,
        description=(
            "不构成推荐或拒绝的补充提示（如样本量偏小、右删失），与 reasons 分开。"
        ),
    )


class Curve(BaseModel):
    """Mean function sampled on the same time axis as the observations.

    The fit behind the curve is the training-segment fit for holdout experiments and
    the last refit of the window for rolling experiments. ``t`` uses the same unit
    and origin as ``Observations.events[].time``.
    """

    t: list[float]
    m: list[float]


class ComparisonMetrics(BaseModel):
    """One model's metrics under one scope; null is undefined, never zero."""

    mae: float | None
    ae: float | None
    mspe: float | None
    rmse: float | None
    r2: float | None


class ComparisonScore(BaseModel):
    """One model's rank and metrics inside a scope; rank is null when not ranked."""

    model: str
    rank: int | None
    n_used: int
    metrics: ComparisonMetrics


class CumulativeAbsError(BaseModel):
    """Cumulative absolute error; values align with the scope's indices."""

    model: str
    values: list[float | None] = Field(
        ...,
        description=(
            "与 indices 一一对应；all 口径与 holdout 实验为空数组，缺失点写 null"
        ),
    )


class ComparisonScope(BaseModel):
    """One scoring scope with its points, rankings and aligned error curves.

    ``common`` keeps every model and uses their shared points; ``comparable``
    first drops models below 50% coverage, then uses the shared points of the
    rest. ``all`` ranks each model on its own valid points and therefore has no
    shared axis: ``indices`` and ``cumulative_abs_error`` are both empty.
    """

    indices: list[int] = Field(
        ...,
        description="该口径的共同评分点；all 口径没有共同横轴，固定为空数组",
    )
    models: list[ComparisonScore]
    cumulative_abs_error: list[CumulativeAbsError] = Field(
        ...,
        description="与 indices 一一对应；all 口径与 holdout 实验固定为空数组",
    )


class ComparisonScopes(BaseModel):
    """The three scopes.

    ``all`` uses each model's own valid points and has no shared axis; ``common``
    keeps every model on their shared points; ``comparable`` drops models below
    50% coverage and then uses the shared points of the rest.
    """

    all: ComparisonScope
    common: ComparisonScope
    comparable: ComparisonScope


class ExcludedModel(BaseModel):
    """A model left out of the comparable scope, with its coverage and the reason."""

    model: str
    coverage: float | None
    reason: str


class ResidualTestOut(BaseModel):
    """Residual summary and white-noise tests; tests are null for short series."""

    model: str
    n: int
    mean: float | None
    std: float | None
    skewness: float | None
    ljung_box_p: float | None
    ljung_box_lag: int | None
    runs_z: float | None
    note: str


class Comparison(BaseModel):
    """Ranking, errors, coverage and residual tests for the comparison page."""

    experiment_id: int
    mode: str
    evaluation_target: Literal["failure_interval", "interval_failure_count"] | None = (
        None
    )
    selected_evaluation: bool | None = None
    scopes: ComparisonScopes
    excluded: list[ExcludedModel]
    residual_tests: list[ResidualTestOut]


class UPlot(BaseModel):
    """PIT u-plot with the KS distance behind d and its direction."""

    n: int
    d: float
    p_value: float
    direction: str
    points: list[list[float]]


class YPlot(BaseModel):
    """y-plot of u against its cumulative mean; points are [i/m, y]."""

    n: int
    d: float
    p_value: float
    points: list[list[float]]


class PrequentialModel(BaseModel):
    """One model's prequential diagnostics."""

    model: str
    n: int
    log_likelihood: float | None
    log_lik_steps: int
    u_plot: UPlot | None
    y_plot: YPlot | None
    note: str | None


class PlrCurve(BaseModel):
    """One PLR path; positive values favour the model over the reference."""

    model: str
    steps: list[int]
    values: list[float] = Field(
        ...,
        description="只累加两个模型都有有限对数密度的共同步，因此保证为有限值；缺失步不进入曲线",
    )


class Plr(BaseModel):
    """Sequential likelihood ratio of every other model against the reference."""

    reference: str = Field(
        ...,
        description=(
            "实际使用的参考模型；请求省略 reference 时回显第一个有预测分布的模型"
        ),
    )
    curves: list[PlrCurve]


class PlrFinal(BaseModel):
    """Final PLR of ``first`` against ``second`` for the pairwise matrix."""

    first: str
    second: str
    final: float


class Prequential(BaseModel):
    """u-plot, y-plot and PLR for a rolling experiment."""

    experiment_id: int
    common_steps: int
    models: list[PrequentialModel]
    plr: Plr
    plr_matrix: list[PlrFinal]


class ProfileCurve(BaseModel):
    """Profile curve points; the log likelihood is the profile value."""

    values: list[float]
    loglik: list[float | None] = Field(
        ...,
        description="不可行点（如 JM 剖面的 −∞）序列化为 null，不截断成一个大数",
    )


class ProfileInterval(BaseModel):
    """Profile interval; a limit that does not exist is null and explained by note."""

    lower: float | None
    upper: float | None
    note: str


class WaldInterval(BaseModel):
    """Symmetric Wald interval θ̂ ± 1.96·se, shown next to the profile interval."""

    lower: float | None
    upper: float | None


class ProfileParameter(BaseModel):
    """One parameter's profile; mle is null when the supremum sits on the boundary."""

    parameter: str
    mle: float | None
    loglik_max: float | None = Field(
        ...,
        description=(
            "剖面上确界 ℓ_max；mle 为 null 时仍给出边界上的上确界，"
            "阈值线取 ℓ_max − threshold"
        ),
    )
    threshold: float
    interval: ProfileInterval
    wald: WaldInterval
    curve: ProfileCurve
    notes: list[str]


class Surface(BaseModel):
    """GO log-likelihood surface around the MLE."""

    a_values: list[float]
    b_values: list[float]
    delta: list[list[float]]
    ridge: list[list[float]]
    mle: list[float] | None


class Profile(BaseModel):
    """Profile likelihood for go (a, b) or jm (N₀), with the GO surface."""

    dataset: str
    model: str
    n: int
    parameters: list[ProfileParameter]
    surface: Surface | None
    surface_note: str | None


class QuantityInterval(BaseModel):
    """A 95% interval for one conclusion quantity; a missing limit is null."""

    lower: float | None
    upper: float | None


class ConclusionQuantity(BaseModel):
    """One conclusion quantity with a delta-method and a bootstrap 95% interval."""

    key: str
    label: str
    unit: str
    value: float | None
    delta: QuantityInterval | None
    bootstrap: QuantityInterval | None
    note: str


class BootstrapInfo(BaseModel):
    """Parametric bootstrap settings and failures; failures are counted."""

    b: int
    failed: int
    seed: int
    reliable: bool = Field(
        ..., description="失败组占比 ≤ 20% 时为 true；false 表示区间不可靠"
    )
    elapsed_s: float


class CustomModelIn(BaseModel):
    """A mean value function m(t) with positive parameters; parsed, never executed."""

    key: str = Field(description="2–16 位小写字母、数字或下划线，字母开头")
    expression: str = Field(max_length=200, description="例如 a*(1-exp(-b*t))")
    description: str = Field(
        "", max_length=60, description="一句话简介；留空时由系统生成"
    )


class AdmissionCheck(BaseModel):
    """One admission test."""

    code: str
    title: str
    passed: bool
    skipped: bool
    detail: str


class AdmissionOut(BaseModel):
    """Admission tests of one candidate; admitted only when none failed."""

    key: str
    expression: str
    params: list[str]
    admitted: bool
    checks: list[AdmissionCheck]


class CustomModelOut(BaseModel):
    """A stored user formula."""

    key: str
    expression: str
    display_name: str = Field(description="模型名称；对应不上已知模型时为“自定义公式”")
    description: str = Field(description="一句话简介")


class SensitivityPointOut(BaseModel):
    """Required test time for one target reliability."""

    target: float
    wait: float | None
    lower: float | None
    upper: float | None
    note: str


class Sensitivity(BaseModel):
    """Wait against target reliability; null means unreachable, with the reason."""

    dataset: str
    model: str
    mission: float
    unit: str
    points: list[SensitivityPointOut]


class AuditMember(BaseModel):
    """One member's own metrics and how many test points it predicted."""

    model: str
    n_used: int
    n_total: int
    metrics: ComparisonMetrics


class AuditWeight(BaseModel):
    """Weight of one member at the last test step."""

    model: str
    weight: float


class AuditRowOut(BaseModel):
    """One approach (A leaky, B validation tail, C dynamic) with one weighting."""

    approach: str = Field(json_schema_extra={"enum": ["A", "B", "C"]})
    method: str
    metrics: ComparisonMetrics
    n_used: int
    weights: list[AuditWeight]
    note: str


class Audit(BaseModel):
    """H5 leakage audit: same members and test segment, different weight sources."""

    dataset: str
    n_train: int
    n_test: int
    tail: int
    best_single: str | None
    members: list[AuditMember]
    rows: list[AuditRowOut]


class FindingOut(BaseModel):
    """One rule-based result in three wordings, with the evidence behind it."""

    code: str
    topic: str = Field(
        description=(
            "trend / data / selection / accuracy / residual / calibration / release"
        )
    )
    level: str = Field(
        description="info / notice / warning",
        json_schema_extra={"enum": ["info", "notice", "warning"]},
    )
    model: str | None
    statement: str = Field(description="结论：给读者看的一句话")
    method: str = Field(description="方法：检验统计量与依据")
    principle: str = Field(description="原理：这个判断是什么意思、有什么局限")


class Insights(BaseModel):
    """Rule-based findings; every sentence is derived from computed results."""

    findings: list[FindingOut]


class KindCheck(BaseModel):
    """Whether the values are acceptable under one data kind."""

    data_kind: str
    error: str | None
    findings: list[FindingOut]


class UploadPreview(BaseModel):
    """What an upload contains; the suggested kind must be confirmed by the user."""

    n_rows: int
    has_header: bool
    columns: list[str]
    column: int | None = Field(description="多列且未指定时为 null")
    sample: list[list[str]]
    suggested_kind: str | None
    confidence: str | None = Field(description="low / medium")
    reason: str | None
    kinds: list[KindCheck]


class Conclusion(BaseModel):
    """H4 card computed on all observations up to ``end_time``; not part of any ranking.

    A quantity that does not exist or a target that is unreachable has value = null
    and the reason in note; an interval that does not exist is null for the same reason.
    """

    dataset: str
    model: str
    status: str
    n: int
    end_time: float
    censored: bool
    mission: float
    target_reliability: float | None
    target_intensity: float | None
    quantities: list[ConclusionQuantity]
    bootstrap: BootstrapInfo
    assumptions: list[str]
    warnings: list[str]
    findings: list[FindingOut]


class SolverTracePoint(BaseModel):
    """Raw parameter coordinates and negative log likelihood."""

    x: list[float | None]
    fun: float | None


class SolverTraceAttempt(BaseModel):
    """One start in its original scale and optimization stage."""

    stage: Literal["profile", "confirmation"]
    selected: bool
    n_iter: int
    message: str
    points: list[SolverTracePoint]


class SolverTrace(BaseModel):
    """Exact fits with opt-in diagnostic paths. No decimation is applied."""

    dataset: str
    model: Literal["go", "jm", "mo", "iss"]
    status: Literal["ok", "not_converged", "at_boundary", "not_identifiable", "failed"]
    warnings: list[str]
    param_names: list[str]
    n_obs: int
    params: dict[str, float] | None
    selected_start: int | None = Field(description="采用起点在 attempts 中的索引。")
    attempts: list[SolverTraceAttempt]
    sampling: Literal["none"]


class GM11Steps(BaseModel):
    """Grey-model inputs, least squares system and next-interval forecast."""

    dataset: str
    unit: str
    m: int
    n_train: int
    original: list[float]
    accumulated: list[float]
    adjacent_means: list[float]
    matrix_b: list[tuple[float, float]]
    vector_y: list[float]
    a: float
    b: float
    alpha: float
    grade: int
    response_formula: str
    response: list[float]
    restored: list[float]
    next_interval: float


class SimulationRequest(RequestModel):
    """Simulation model and parameters for the shared worker."""

    model: Literal["go", "mo", "delayed_s"]
    params: dict[str, float] = Field(
        description="GO 和延迟 S 型需要 a、b；MO 需要 lambda0、theta。所有参数为正。"
    )
    horizon: float = Field(gt=0, le=1e9, allow_inf_nan=False)
    reps: int = Field(default=200, ge=1, le=2000)
    seed: int = Field(
        default=0,
        ge=0,
        le=9_007_199_254_740_991,
        description="请求为安全整数，结果种子用十进制字符串以保留全部位。",
    )


class SimulationCoverage(BaseModel):
    """Binomial interval and the coverage numerator and denominator."""

    covered: int
    total: int
    rate: float | None
    lower: float | None
    upper: float | None


class SimulationParameter(BaseModel):
    truth: float
    bias: float | None
    rmse: float | None
    wald_ok: SimulationCoverage
    wald_all: SimulationCoverage
    profile_ok: SimulationCoverage
    profile_all: SimulationCoverage
    wald_unavailable_ok: int
    profile_unavailable_ok: int


class SimulationReplication(BaseModel):
    seed: str = Field(
        description="派生种子可超出 JavaScript 安全整数，用字符串保留全部位。"
    )
    n_events: int
    status: str
    reason: str
    estimates: dict[str, float]
    wald_covered: dict[str, bool | None]
    profile_covered: dict[str, bool | None]


class SimulationResult(BaseModel):
    model: str
    params: dict[str, float]
    horizon: float
    reps: int
    seed: str = Field(description="和逐次复测种子采用相同的十进制字符串格式。")
    expected_events: float
    statuses: dict[str, int]
    parameters: dict[str, SimulationParameter]
    replications: list[SimulationReplication]
    label: Literal["模拟数据"]
    method: str


class SimulationJob(BaseModel):
    id: str
    status: Literal["queued", "running", "done", "failed", "cancelled"]
    done: int
    total: int
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    cancel_requested: bool
    error: str | None
    result: SimulationResult | None


class AssistantStatus(BaseModel):
    """Only deployment readiness and model name."""

    configured: bool
    model: str


class AssistantConclusionRequest(RequestModel):
    model: Literal["jm", "go", "mo", "iss"]
    mission: float = Field(gt=0, allow_inf_nan=False)
    target_reliability: float = Field(default=0.9, gt=0, lt=1)
    target_intensity: float | None = Field(default=None, gt=0, allow_inf_nan=False)


class AssistantTurn(RequestModel):
    """One earlier message of the conversation shown on the page."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)


class AssistantRequest(RequestModel):
    question: str = Field(min_length=1, max_length=500)
    include_observations: bool = Field(
        default=False, description="明确授权本次发送图表使用的原始观测。"
    )
    conclusion: AssistantConclusionRequest | None = None
    history: list[AssistantTurn] = Field(
        default_factory=list,
        max_length=12,
        description="此前的问答，按时间先后排列，只用于理解追问。",
    )


class AssistantResponse(BaseModel):
    answer: str
    checked: NumberCheck
    model: str
    usage: dict[str, int]
    elapsed_s: float
    context_truncated: bool
    sent_context: str = Field(
        description="逐字返回本次发送并参与数字核对的 JSON 摘要。"
    )


AnnotationPage = Literal["dataset", "experiment"]
AnnotationChart = Literal[
    "cumulative", "observations", "laplace", "mean_interval", "fit", "prediction"
]
AnnotationBody = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)
]


class AnnotationTarget(RequestModel):
    """A chart scoped to the dataset name or experiment ID shown on its page."""

    page: AnnotationPage
    chart: AnnotationChart
    object_kind: Literal["dataset", "experiment"]
    object_id: str = Field(min_length=1, max_length=100)


class AnnotationCreate(AnnotationTarget):
    body: AnnotationBody


class AnnotationUpdate(RequestModel):
    body: AnnotationBody


class AnnotationOut(AnnotationCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime


FeatureTag = Literal[
    "imperfect_debugging",
    "testing_effort",
    "fault_introduction",
    "s_shaped",
    "power_law",
]


class ModelAdviceRequest(RequestModel):
    n_train: int = Field(ge=2, strict=True)
    tags: list[FeatureTag] = Field(max_length=5, default_factory=list)
    requirement: str = Field(default="", max_length=1000)
    use_ai: bool = False
    web_search: bool = False


class ModelAdviceExperiment(ExperimentRequest):
    models: list[str] = Field(default_factory=list)


class ModelAdviceSelection(RequestModel):
    candidate_id: str
    experiment: ModelAdviceExperiment


class AdviceModelScore(BaseModel):
    key: str
    fit_status: str
    n_common: int
    mae: float | None
    reason: str | None


class AdviceAssessment(BaseModel):
    adequate: bool
    reasons: list[str]
    n_train: int
    n_validation: int
    evaluation_target: Literal["failure_interval", "interval_failure_count"]
    trend: str
    recommendation: list[str]
    builtins: list[AdviceModelScore]


class AdviceReference(BaseModel):
    title: str
    doi: str | None = None
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    location: str | None = None
    status: Literal["verified", "title_mismatch", "not_found", "unverified"]


class AdviceParameter(BaseModel):
    name: str
    meaning: str
    constraints: str


class ModelCatalogEntry(BaseModel):
    key: str
    name: str
    expression: str
    parameters: list[AdviceParameter]
    data_kinds: list[Literal["event", "grouped"]]
    trends: list[str]
    tags: list[FeatureTag]
    assumptions: list[str]
    references: list[AdviceReference]


class AdviceCheck(BaseModel):
    step: str
    status: Literal["passed", "rejected", "skipped"]
    reason: str | None = None


class AdviceCandidate(BaseModel):
    id: str
    source: Literal["catalog", "ai"]
    catalog_key: str | None = None
    equivalent_catalog_key: str | None = None
    label: str
    expression: str | None
    rank: int | None = None
    score: AdviceModelScore | None = None
    verification: list[AdviceCheck]
    parameters: list[AdviceParameter] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    references: list[AdviceReference]
    rationale: str | None = None
    rationale_numbers: NumberCheck | None = None


class AdviceProvider(BaseModel):
    status: Literal["ok", "disabled", "timeout", "upstream_error", "invalid_output"]
    reason: str | None
    sent_context: str | None
    context_truncated: bool
    model: str | None
    web_search_used: bool
    usage: dict[str, int]


class AdviceResult(BaseModel):
    assessment: AdviceAssessment
    candidates: list[AdviceCandidate]
    ai: AdviceProvider


class ModelAdviceJob(BaseModel):
    id: str
    status: Literal["queued", "running", "saving", "done", "failed", "cancelled"]
    done: int
    total: int | None
    stage: str | None
    cancel_requested: bool
    error: str | None
    result: AdviceResult | None


class StoredAdviceModel(BaseModel):
    key: str
    display_name: str
    expression: str
    scope: Literal["library", "experiment"]
    source: Literal["user", "catalog", "ai"]
    retired_at: datetime | None
