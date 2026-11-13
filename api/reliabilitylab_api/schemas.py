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
