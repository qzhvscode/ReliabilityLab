"""Pydantic request and response models for the REST contract.

All numeric fields that may be undefined or non-finite are typed as optional and
filled with ``None``; the accompanying status string remains authoritative.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class RequestModel(BaseModel):
    """Reject unknown fields so contract drift is visible instead of silent."""

    model_config = ConfigDict(extra="forbid")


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


class RollingSpecIn(RequestModel):
    """Rolling window request; omitted values follow the core defaults."""

    start: int | None = Field(
        None, ge=1, description="初始历史长度，默认 max(ceil(n/2), 20)"
    )
    refit_every: int = Field(1, ge=1, description="每隔多少步重新拟合")
    end: int | None = Field(None, ge=1, description="最后一个预测的失效序号，默认 n")


class ExperimentRequest(RequestModel):
    """Experiment specification submitted to the synchronous runner."""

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
    """Fixed failure envelope for uploads and the three new dataset endpoints."""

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
