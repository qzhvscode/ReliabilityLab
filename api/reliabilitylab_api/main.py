"""FastAPI application exposing data, models and persisted experiments.

``POST /experiments`` runs synchronously; ``POST /experiment-jobs`` runs the same
experiment in the background with progress. Persistence is delegated to the repository
so the same result object feeds the CLI, the database and HTTP.
"""

from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import math
import re
import tempfile
from collections import OrderedDict
from collections.abc import AsyncIterator, Callable, Iterable, Iterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Annotated, Any
from uuid import uuid4

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response
from reliabilitylab.data.contracts import (
    DataKind,
    EventData,
    GroupedData,
    from_failure_times,
    from_grouped,
    from_intervals,
)
from reliabilitylab.data.eda import summarize
from reliabilitylab.data.io import LoadedTable, infer_kind, load_table
from reliabilitylab.data.registry import dataset_sha256, list_datasets, load_dataset
from reliabilitylab.decision.conclusion import (
    SUPPORTED as CONCLUSION_MODELS,
)
from reliabilitylab.decision.conclusion import (
    conclusion_card,
)
from reliabilitylab.decision.health import health_findings
from reliabilitylab.decision.insights import (
    Finding,
    ModelScore,
    accuracy_findings,
    calibration_findings,
    coverage_finding,
    dataset_findings,
    likelihood_finding,
    release_findings,
    residual_findings,
)
from reliabilitylab.decision.numbercheck import check_numbers
from reliabilitylab.decision.sensitivity import sensitivity_curve
from reliabilitylab.ensemble.audit import AuditReport, AuditSpec
from reliabilitylab.ensemble.rolling import combine_all
from reliabilitylab.experiment import (
    ExperimentResult,
    ExperimentSpec,
    Progress,
    model_registry,
    run_audit,
    run_experiment,
)
from reliabilitylab.extensions import check_formula, check_key, load_plugins_from_env
from reliabilitylab.models.base import FitStatus, IntervalForecast, PredStatus
from reliabilitylab.models.catalog import CATALOG, SUMMARIES, find_equivalent
from reliabilitylab.models.formula import (
    Formula,
    FormulaError,
    FormulaNHPP,
    formula_model,
)
from reliabilitylab.models.registry import register_model, unregister_model
from reliabilitylab.report.talk import TalkChart, render_talk
from reliabilitylab.validation.metrics import MetricSet, compute_metrics
from reliabilitylab.validation.model_advice import advice_training_data
from reliabilitylab.validation.prequential import plr, u_plot, y_plot
from reliabilitylab.validation.profile import (
    Profile as CoreProfile,
)
from reliabilitylab.validation.profile import (
    go_profile,
    jm_profile,
)
from reliabilitylab.validation.recommend import recommend
from reliabilitylab.validation.residuals import residual_summary
from reliabilitylab.validation.rolling import (
    RollingPoint,
    RollingResult,
    RollingSpec,
    compare_rolling,
)
from reliabilitylab.validation.simulation import (
    SIMULATION_PARAMETERS,
    expected_event_count,
    simulate,
)
from reliabilitylab.validation.solver_trace import (
    TRACE_MODELS,
    TraceError,
    gm_window,
    solver_trace,
    training_data,
)
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from reliabilitylab_api.annotations import (
    ChartTarget,
    add_annotation,
    delete_annotation,
    list_annotations,
    update_annotation,
)
from reliabilitylab_api.assistant import (
    AssistantError,
    AssistantSettings,
    ask_deepseek,
    build_context,
    chart_focus,
    chart_points,
    metric_rankings,
)
from reliabilitylab_api.bundle_hook import BundleExportError, export_saved_bundle
from reliabilitylab_api.config import Settings, SurveySettings
from reliabilitylab_api.jobs import JobFailed, JobManager, JobState, TooManyJobs
from reliabilitylab_api.model_advisor import evaluate_advice_job
from reliabilitylab_api.models import CustomModel, Dataset, Experiment
from reliabilitylab_api.repository import (
    DatasetInUseError,
    dataset_names,
    delete_uploaded_dataset,
    load_experiment,
    load_stored_dataset,
    save_experiment,
    store_uploaded_dataset,
)
from reliabilitylab_api.schemas import (
    MAX_CHECK_TEXT_LENGTH,
    AdmissionCheck,
    AdmissionOut,
    AicRow,
    AnnotationChart,
    AnnotationCreate,
    AnnotationOut,
    AnnotationPage,
    AnnotationUpdate,
    AssistantRequest,
    AssistantResponse,
    AssistantStatus,
    Audit,
    AuditMember,
    AuditRowOut,
    AuditWeight,
    BootstrapInfo,
    Comparison,
    ComparisonMetrics,
    ComparisonScope,
    ComparisonScopes,
    ComparisonScore,
    Conclusion,
    ConclusionQuantity,
    CumulativeAbsError,
    Curve,
    CustomModelIn,
    CustomModelOut,
    DatasetDetail,
    DatasetSummary,
    ErrorResponse,
    EventObservation,
    ExcludedModel,
    ExperimentCreated,
    ExperimentDetail,
    ExperimentRequest,
    ExperimentSummary,
    FindingOut,
    GM11Steps,
    GroupObservation,
    HealthResponse,
    Insights,
    JobOut,
    KindCheck,
    LaplacePoint,
    MeanTest,
    MetricValue,
    ModelAdviceJob,
    ModelAdviceRequest,
    ModelAdviceSelection,
    ModelCatalogEntry,
    ModelInfo,
    NumberCheck,
    NumberCheckRequest,
    Observations,
    Plr,
    PlrCurve,
    PlrFinal,
    PredictionOut,
    Prequential,
    PrequentialModel,
    Profile,
    ProfileCurve,
    ProfileInterval,
    ProfileParameter,
    QuantityInterval,
    Recommendation,
    RecommendationEvidence,
    RecommendedModel,
    RejectedModel,
    ResidualTestOut,
    RunDetail,
    Sensitivity,
    SensitivityPointOut,
    SimulationJob,
    SimulationRequest,
    SolverTrace,
    StoredAdviceModel,
    Surface,
    TrendInfo,
    UploadPreview,
    UPlot,
    WaldInterval,
    YPlot,
)
from reliabilitylab_api.survey_snapshot import SurveySnapshot, read_survey

FRONTEND_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]

NAME_PATTERN = re.compile(r"^[a-z0-9_-]{1,40}$")
MAX_UPLOAD_BYTES = 1024 * 1024
MAX_UPLOAD_ROWS = 10000


class ApiError(Exception):
    """Failure with the fixed envelope the contract promises for new endpoints."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        field: str | None = None,
        detail: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.field = field
        self.detail = detail

    def payload(self) -> dict[str, object]:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "field": self.field,
                "detail": self.detail,
            }
        }


def _resolve_dataset(
    session: Session, name: str
) -> tuple[EventData | GroupedData, str, str]:
    """Load a dataset from the registry or the database, with source and SHA."""
    if name in set(list_datasets()):
        try:
            data = load_dataset(name)
        except ValueError as exc:
            raise ApiError(
                422, "unknown_dataset", f"数据集读取失败：{exc}", field="name"
            ) from exc
        return data, "builtin", dataset_sha256(name)
    try:
        data = load_stored_dataset(session, name)
    except LookupError as exc:
        raise ApiError(
            422, "unknown_dataset", f"未知数据集：{name}", field="name"
        ) from exc
    except ValueError as exc:
        raise ApiError(
            422, "unknown_dataset", f"数据集读取失败：{exc}", field="name"
        ) from exc
    stored = session.scalar(select(Dataset).where(Dataset.name == name))
    assert stored is not None  # load_stored_dataset already raised otherwise
    return data, "upload", stored.sha256


def _dataset_detail(
    name: str, data: EventData | GroupedData, source: str
) -> DatasetDetail:
    """Build the detail payload from any loaded dataset."""
    report = summarize(data)
    verdict = report.verdict
    running = report.running_mean
    return DatasetDetail(
        name=name,
        data_kind=report.kind,
        unit=report.unit,
        n=report.n,
        censored=report.censored,
        mean=_finite(report.mean),
        median=_finite(report.median),
        cv=_finite(report.cv),
        outlier_count=report.outlier_count,
        zero_indices=list(report.zero_indices),
        divisible_by_60=_finite(report.divisible_by_60),
        trend=TrendInfo(
            category=verdict.category.value,
            reasons=list(verdict.reasons),
            recommended_families=list(verdict.recommended_families),
            threshold=verdict.threshold,
            peak_u=_finite(verdict.peak_u),
            peak_k=verdict.peak_k,
            segment_u=_finite(verdict.segment_u),
        ),
        laplace=[
            LaplacePoint(k=index, u=_finite(value))
            for index, value in enumerate(report.laplace, start=2)
        ],
        running_mean=None if running is None else [_finite(value) for value in running],
        source=source,
    )


def _upload_failure(exc: ValueError) -> ApiError:
    """Map a core validation message to the contract's error code."""
    text = str(exc)
    lowered = text.lower()
    if "end_time" in lowered:
        return ApiError(
            422,
            "invalid_parameter",
            "观测截止时间不能早于最后一次失效",
            field="end_time",
            detail=text,
        )
    if lowered.startswith("unit"):
        return ApiError(
            422, "invalid_parameter", "单位不能为空", field="unit", detail=text
        )
    if lowered.startswith("times must be nonnegative"):
        # The core checks sign, order and total length of failure times at once.
        return ApiError(
            422,
            "non_monotonic_times",
            "失效时刻须非负、从不下降，且最后一个大于 0",
            field="file",
            detail=text,
        )
    if "nonnegative" in lowered:
        return ApiError(
            422,
            "negative_value",
            "存在负数：间隔或计数必须非负",
            field="file",
            detail=text,
        )
    if "monoton" in lowered or "increasing" in lowered:
        return ApiError(
            422,
            "non_monotonic_times",
            "失效时刻必须严格单调递增",
            field="file",
            detail=text,
        )
    if "numeric" in lowered:
        return ApiError(
            422,
            "invalid_number",
            "文件中有无法解析为数字的值",
            field="file",
            detail=text,
        )
    return ApiError(422, "invalid_number", "数据校验失败", field="file", detail=text)


async def _read_upload(file: UploadFile) -> tuple[bytes, str]:
    """Read at most the allowed size and decode it; nothing is repaired."""
    chunks: list[bytes] = []
    received = 0
    while chunk := await file.read(64 * 1024):
        received += len(chunk)
        if received > MAX_UPLOAD_BYTES:
            raise ApiError(
                413,
                "file_too_large",
                f"文件超过 {MAX_UPLOAD_BYTES // 1024} KB",
                field="file",
                detail=f"超过 {received} bytes",
            )
        chunks.append(chunk)
    content = b"".join(chunks)
    if not content:
        raise ApiError(422, "empty_file", "文件为空", field="file")
    try:
        return content, content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ApiError(
            422,
            "invalid_encoding",
            "文件不是 UTF-8 编码",
            field="file",
            detail=str(exc),
        ) from exc


def _read_table(text: str, kind: DataKind, column: int | None) -> LoadedTable:
    """Parse one numeric column with the core rules and the row limit."""
    with tempfile.NamedTemporaryFile(
        "w", suffix=".csv", delete=False, encoding="utf-8", newline=""
    ) as handle:
        handle.write(text)
        temp_path = Path(handle.name)
    try:
        table = load_table(temp_path, kind, column, header=None)
    except ValueError as exc:
        raise _upload_failure(exc) from exc
    finally:
        temp_path.unlink(missing_ok=True)
    if len(table.values) > MAX_UPLOAD_ROWS:
        raise ApiError(
            413,
            "too_many_rows",
            f"行数超过 {MAX_UPLOAD_ROWS}",
            field="file",
            detail=f"{len(table.values)} rows",
        )
    return table


def _build_data(
    values: Any, kind: str, unit: str, end_time: float | None
) -> EventData | GroupedData:
    """Build the data object for a declared kind, or explain why it cannot be."""
    try:
        if kind == DataKind.INTERFAILURE_TIMES:
            return from_intervals(values, unit=unit)
        if kind == DataKind.FAILURE_TIMES:
            return from_failure_times(values, end_time, unit=unit)
        if any(not float(value).is_integer() for value in values):
            raise ApiError(
                422, "invalid_number", "grouped_counts 必须为整数", field="file"
            )
        edges = [float(index) for index in range(len(values) + 1)]
        return from_grouped(edges, values.astype(int), unit=unit)
    except ValueError as exc:
        raise _upload_failure(exc) from exc


_KIND_REASONS = {
    DataKind.FAILURE_TIMES: "数值从不下降，像累计失效时刻；也可能是间隔或计数。",
    DataKind.GROUPED_COUNTS: "都是非负整数且含 0，像分组计数；也可能是取整的间隔。",
    DataKind.INTERFAILURE_TIMES: "数值有升有降，像失效间隔。",
}


def _preview(text: str, column: int | None, unit: str) -> UploadPreview:
    """Describe an uploaded table without storing it."""
    rows = [row for row in csv.reader(io.StringIO(text)) if any(c.strip() for c in row)]
    if not rows:
        raise ApiError(422, "empty_file", "文件为空", field="file")

    def numeric(cell: str) -> bool:
        try:
            float(cell)
        except ValueError:
            return False
        return True

    has_header = not all(numeric(cell) for cell in rows[0])
    body = rows[1:] if has_header else rows
    width = len(rows[0])
    columns = [
        (rows[0][i].strip() if has_header else "") or f"第 {i + 1} 列"
        for i in range(width)
    ]
    chosen = 0 if width == 1 else column
    if chosen is not None and not 0 <= chosen < width:
        raise ApiError(422, "invalid_parameter", "列号超出范围", field="column")
    preview = UploadPreview(
        n_rows=len(body),
        has_header=has_header,
        columns=columns,
        column=chosen,
        sample=body[:8],
        suggested_kind=None,
        confidence=None,
        reason=None,
        kinds=[],
    )
    if chosen is None:
        return preview
    values = _read_table(text, DataKind.INTERFAILURE_TIMES, chosen).values
    try:
        kind, confidence, _reasons = infer_kind(values)
    except ValueError as exc:
        raise _upload_failure(exc) from exc
    preview.suggested_kind = kind.value
    preview.confidence = confidence
    preview.reason = _KIND_REASONS[kind] + "数值本身不能确定口径，请对照来源确认。"
    for option in (
        DataKind.INTERFAILURE_TIMES,
        DataKind.FAILURE_TIMES,
        DataKind.GROUPED_COUNTS,
    ):
        try:
            findings = _findings(
                health_findings(_build_data(values, option, unit, None))
            )
            preview.kinds.append(
                KindCheck(data_kind=option.value, error=None, findings=findings)
            )
        except ApiError as exc:
            preview.kinds.append(
                KindCheck(data_kind=option.value, error=exc.message, findings=[])
            )
    return preview


def _finite(value: Any) -> float | None:
    """Return a JSON-safe float; NaN and infinities become null, not zero."""
    if value is None:
        return None
    number = float(value)
    return number if math.isfinite(number) else None


@lru_cache(maxsize=128)
def cached_summary(name: str, sha256: str) -> Any:
    """EDA summary keyed by (name, checksum); a registry update changes the key."""
    return summarize(load_dataset(name))


_RECOMMENDATIONS: OrderedDict[tuple[Any, ...], Any] = OrderedDict()
_RECOMMENDATION_LIMIT = 128
_RECOMMENDATION_LOCK = Lock()


def cached_recommendation(
    name: str, source: str, sha256: str, data: EventData | GroupedData
) -> Any:
    """Full-data recommendation; the key holds everything the result depends on.

    An uploaded file's checksum covers its bytes only, so the observation kind, unit
    and end time are part of the key: the same numbers read another way are other data.
    """
    end = float(data.end_time) if isinstance(data, EventData) else None
    key = (name, source, sha256, data.meta.data_kind.value, data.unit, end)
    with _RECOMMENDATION_LOCK:
        if key in _RECOMMENDATIONS:
            _RECOMMENDATIONS.move_to_end(key)
            return _RECOMMENDATIONS[key]
    advice = recommend(data, scope="full_data")
    with _RECOMMENDATION_LOCK:
        _RECOMMENDATIONS[key] = advice
        while len(_RECOMMENDATIONS) > _RECOMMENDATION_LIMIT:
            _RECOMMENDATIONS.popitem(last=False)
    return advice


def _finite_map(values: dict[str, Any] | None) -> dict[str, float | None] | None:
    """Sanitize a parameter or standard-error mapping."""
    if values is None:
        return None
    return {str(key): _finite(value) for key, value in values.items()}


def _load_detail(session: Session, experiment_id: int) -> dict[str, Any]:
    """Load a persisted experiment or raise the envelope's 404."""
    try:
        return load_experiment(session, experiment_id)
    except LookupError as exc:
        raise ApiError(
            404,
            "unknown_experiment",
            f"未知实验：{experiment_id}",
            field="experiment_id",
        ) from exc


def _experiment_detail_payload(
    experiment_id: int, detail: dict[str, Any]
) -> ExperimentDetail:
    return ExperimentDetail(
        **_summary(experiment_id, detail),
        dataset_sha256=detail["dataset_sha256"],
        spec=detail["spec"],
        common=detail["common"],
        runs=[_run_detail(name, run) for name, run in detail["runs"].items()],
    )


def _metrics_payload(rows: dict[str, Any] | None) -> ComparisonMetrics | None:
    """Stored metric rows for one scope, or None when the scope was not scored."""
    if not rows:
        return None
    return ComparisonMetrics(
        mae=_finite(rows.get("mae", {}).get("value")),
        ae=_finite(rows.get("ae", {}).get("value")),
        mspe=_finite(rows.get("mspe", {}).get("value")),
        rmse=_finite(rows.get("rmse", {}).get("value")),
        r2=_finite(rows.get("r2", {}).get("value")),
    )


def _scope_indices(common: dict[str, Any], scope: str) -> list[int]:
    if scope == "all":
        return []
    key = "indices" if scope == "common" else "comparable_indices"
    return list(common.get(key) or [])


def _scope_ranks(
    common: dict[str, Any], scope: str, scores: dict[str, float | None]
) -> dict:
    if scope == "all":
        ordered = sorted(
            (value, name) for name, value in scores.items() if value is not None
        )
        ranks = {name: None for name in scores}
        for rank, (_, name) in enumerate(ordered, 1):
            ranks[name] = rank
        return ranks
    key = "ranks" if scope == "common" else "comparable_ranks"
    return common.get(key) or {}


def _cumulative_curves(
    runs: dict[str, Any], indices: list[int], names: list[str]
) -> list[CumulativeAbsError]:
    """Cumulative |actual − point| on the shared indices, aligned with ``indices``."""
    curves = []
    for name in names:
        points = {point["index"]: point for point in runs[name]["predictions"]}
        running = 0.0
        values: list[float | None] = []
        for index in indices:
            point = points.get(index)
            if point is None or point["point"] is None:
                values.append(None)
                continue
            running += abs(float(point["actual"]) - float(point["point"]))
            values.append(running)
        curves.append(CumulativeAbsError(model=name, values=values))
    return curves


def _comparison_payload(experiment_id: int, detail: dict[str, Any]) -> Comparison:
    """Build the comparison page payload from the persisted run and board."""
    runs = detail["runs"]
    common = detail.get("common") or {}
    rolling = detail["mode"] == "rolling"

    def build(scope: str) -> ComparisonScope:
        indices = _scope_indices(common, scope)
        scores: dict[str, float | None] = {}
        metrics_by_name: dict[str, ComparisonMetrics] = {}
        used: dict[str, int] = {}
        for name, run in runs.items():
            metrics = _metrics_payload(run["metrics"].get(scope))
            if metrics is None:
                continue
            metrics_by_name[name] = metrics
            scores[name] = metrics.mae
            used[name] = int(run["metrics"][scope]["mae"]["n_used"])
        ranks = _scope_ranks(common, scope, scores)
        ordered = sorted(
            metrics_by_name,
            key=lambda name: (
                ranks.get(name) is None,
                ranks.get(name) or 10**6,
                name,
            ),
        )
        models = [
            ComparisonScore(
                model=name,
                rank=ranks.get(name),
                n_used=used[name],
                metrics=metrics_by_name[name],
            )
            for name in ordered
        ]
        curves = (
            _cumulative_curves(runs, indices, ordered)
            if rolling and scope != "all"
            else []
        )
        return ComparisonScope(
            indices=indices, models=models, cumulative_abs_error=curves
        )

    excluded = [
        ExcludedModel(
            model=name,
            coverage=_finite(coverage),
            reason="覆盖不足（<50%），未参与可比排名",
        )
        for name, coverage in sorted((common.get("excluded") or {}).items())
    ]
    residual_tests = []
    for name in sorted(runs):
        values = [
            float(point["actual"]) - float(point["point"])
            for point in runs[name]["predictions"]
            if point["status"] == "ok"
            and point["point"] is not None
            and math.isfinite(float(point["point"]))
        ]
        test = residual_summary(name, values)
        residual_tests.append(
            ResidualTestOut(
                model=test.model,
                n=test.n,
                mean=_finite(test.mean),
                std=_finite(test.std),
                skewness=_finite(test.skewness),
                ljung_box_p=_finite(test.ljung_box_p),
                ljung_box_lag=test.ljung_box_lag,
                runs_z=_finite(test.runs_z),
                note=test.note,
            )
        )
    return Comparison(
        experiment_id=experiment_id,
        mode=detail["mode"],
        evaluation_target=detail["spec"].get("evaluation_target"),
        selected_evaluation=bool(detail["spec"].get("selection")),
        scopes=ComparisonScopes(
            all=build("all"), common=build("common"), comparable=build("comparable")
        ),
        excluded=excluded,
        residual_tests=residual_tests,
    )


def _predictive_steps(run: dict[str, Any]) -> dict[int, float]:
    return {
        int(point["index"]): float(point["logpdf"])
        for point in run["predictions"]
        if point.get("logpdf") is not None
    }


def _evaluate_prequential(
    experiment_id: int, detail: dict[str, Any], reference: str | None
) -> Prequential:
    """Compute u/y plots and PLR from the persisted prequential columns."""
    runs = detail["runs"]
    logs = {name: _predictive_steps(run) for name, run in runs.items()}
    if reference is None:
        candidates = []
        for name, run in runs.items():
            has_u = any(point.get("u") is not None for point in run["predictions"])
            if logs[name] or has_u:
                candidates.append(name)
        if not candidates:
            raise ApiError(
                422,
                "invalid_parameter",
                "实验中没有带预测分布的模型，无法做诊断",
                field="reference",
            )
        reference = candidates[0]
    else:
        reference = reference.strip().upper()
        if reference not in runs:
            raise ApiError(
                422,
                "invalid_parameter",
                f"参考模型 {reference} 不在该实验中",
                field="reference",
            )

    predictive = [name for name in runs if logs[name]]
    common_steps = (
        sorted(set.intersection(*(set(logs[name]) for name in predictive)))
        if predictive
        else []
    )

    models = []
    for name, run in runs.items():
        us = [
            float(point["u"])
            for point in run["predictions"]
            if point.get("u") is not None
        ]
        notes = []
        u_payload = None
        try:
            plotted = u_plot(us)
            ordered = sorted(us)
            points = [
                [float(value), (position + 1) / len(ordered)]
                for position, value in enumerate(ordered)
            ]
            u_payload = UPlot(
                n=plotted.n,
                d=plotted.d,
                p_value=plotted.p_value,
                direction=plotted.direction,
                points=points,
            )
            if plotted.excluded:
                notes.append(f"u-plot 排除 {plotted.excluded} 个非有限或越界值")
        except ValueError:
            notes.append("有效 u 少于 3 个，u-plot 不可用")
        y_payload = None
        try:
            plotted_y = y_plot(us)
            y_payload = YPlot(
                n=plotted_y.n,
                d=plotted_y.d,
                p_value=plotted_y.p_value,
                points=[
                    [index / plotted_y.n, value] for index, value in plotted_y.points
                ],
            )
            if plotted_y.excluded:
                notes.append(f"y-plot 排除 {plotted_y.excluded} 个 u=1 或非有限值")
        except ValueError:
            notes.append("有效 u 少于 3 个或 u=1 过多，y-plot 不可用")
        if not logs[name]:
            notes.append("模型没有预测分布，PLR 不可用")
        total = (
            float(sum(logs[name][step] for step in common_steps))
            if logs[name] and common_steps
            else None
        )
        models.append(
            PrequentialModel(
                model=name,
                n=len(us),
                log_likelihood=_finite(total),
                log_lik_steps=len(common_steps) if total is not None else 0,
                u_plot=u_payload,
                y_plot=y_payload,
                note="；".join(notes) or None,
            )
        )

    curves = []
    reference_logs = logs[reference]
    if reference_logs:
        for name in sorted(runs):
            if name == reference or not logs[name]:
                continue
            shared = sorted(set(logs[name]) & set(reference_logs))
            if len(shared) < 3:
                continue
            curve = plr(
                [logs[name][step] for step in shared],
                [reference_logs[step] for step in shared],
                shared,
                (name, reference),
            )
            curves.append(
                PlrCurve(
                    model=name,
                    steps=list(curve.steps),
                    values=list(curve.cumulative),
                )
            )

    matrix = []
    for first in sorted(runs):
        if not logs[first]:
            continue
        for second in sorted(runs):
            if first == second or not logs[second]:
                continue
            shared = sorted(set(logs[first]) & set(logs[second]))
            if len(shared) < 3:
                continue
            matrix.append(
                PlrFinal(
                    first=first,
                    second=second,
                    final=float(
                        sum(logs[first][step] - logs[second][step] for step in shared)
                    ),
                )
            )
    return Prequential(
        experiment_id=experiment_id,
        common_steps=len(common_steps),
        models=models,
        plr=Plr(reference=reference, curves=curves),
        plr_matrix=matrix,
    )


def _profile_notes(profile: CoreProfile) -> list[str]:
    """Core notes plus the ℓ_max caveat when the supremum has no point estimate."""
    notes = list(profile.notes)
    if profile.mle is None and math.isfinite(profile.loglik_max):
        notes.append(
            "mle 为 null：loglik_max 是边界或搜索上界上的似然上确界，"
            "阈值线 ℓ_max − threshold 仍可用"
        )
    return notes


def _profile_payload(name: str, data: EventData | GroupedData, model: str) -> Profile:
    """Profile likelihood for GO or JM on the full data."""
    if not isinstance(data, EventData):
        raise ApiError(
            422,
            "not_applicable",
            "分组数据没有失效时刻，不做间隔似然剖面",
            field="name",
        )
    key = model.strip().lower()
    if key == "go":
        a_profile, b_profile, surface = go_profile(data)
        profiles = [a_profile, b_profile]
        surface_payload = None
        surface_note = surface.note or None
        if surface.a_values:
            surface_payload = Surface(
                a_values=list(surface.a_values),
                b_values=list(surface.b_values),
                delta=[[_finite(value) for value in row] for row in surface.delta],
                ridge=[[float(b), float(a)] for b, a in surface.ridge],
                mle=None
                if surface.mle is None
                else [float(surface.mle[0]), float(surface.mle[1])],
            )
            surface_note = None
        elif not surface_note:
            surface_note = "似然上确界在边界上，二维曲面没有意义"
    elif key == "jm":
        profiles = [jm_profile(data)]
        surface_payload = None
        surface_note = "JM 没有二维曲面，只给出 N₀ 剖面"
    else:
        raise ApiError(
            422,
            "unsupported_model",
            "剖面接口只支持 model=go 或 model=jm",
            field="model",
        )
    parameters = [
        ProfileParameter(
            parameter=item.parameter,
            mle=_finite(item.mle),
            loglik_max=_finite(item.loglik_max),
            threshold=item.threshold,
            interval=ProfileInterval(
                lower=_finite(item.interval.lower),
                upper=_finite(item.interval.upper),
                note=item.interval.note,
            ),
            wald=WaldInterval(
                lower=_finite(item.wald_lower), upper=_finite(item.wald_upper)
            ),
            curve=ProfileCurve(
                values=[float(value) for value in item.curve.values],
                loglik=[_finite(value) for value in item.curve.loglik],
            ),
            notes=_profile_notes(item),
        )
        for item in profiles
    ]
    return Profile(
        dataset=name,
        model=key,
        n=data.n,
        parameters=parameters,
        surface=surface_payload,
        surface_note=surface_note,
    )


_CUSTOM: dict[str, str] = {}
_CUSTOM_LOCK = Lock()


def _sync_custom(session: Session) -> None:
    """Make the process registry hold exactly the stored formulas.

    Stored formulas passed admission before they were saved; they are parsed again,
    never executed. Models registered by local plugins are not touched.
    """
    stored = {
        row.key: row.expression
        for row in session.scalars(
            select(CustomModel).where(
                CustomModel.scope == "library", CustomModel.retired_at.is_(None)
            )
        ).all()
    }
    with _CUSTOM_LOCK:
        for key in set(_CUSTOM) - set(stored):
            unregister_model(key)
            del _CUSTOM[key]
        for key, expression in stored.items():
            if _CUSTOM.get(key) != expression:
                register_model(key, formula_model(key, expression))
                _CUSTOM[key] = expression


def _custom_model_out(row: CustomModel) -> CustomModelOut:
    """Name and introduce a stored formula.

    The user's own sentence wins, then the catalog entry with the same mean function,
    then the reason the assistant gave; otherwise the formula speaks for itself.
    """
    detail = row.source_detail or {}
    known = find_equivalent(row.expression)
    description = detail.get("description") or ""
    if not description and known is not None:
        description = SUMMARIES[known.key]
    if not description and detail.get("rationale"):
        reason = " ".join(str(detail["rationale"]).split())
        description = "AI 提出：" + (reason if len(reason) <= 60 else reason[:60] + "…")
    name = row.display_name
    if name == row.key:
        name = known.name if known is not None else "自定义公式"
    return CustomModelOut(
        key=row.key,
        expression=row.expression,
        display_name=name,
        description=description or "自己填写的均值函数，没有简介。",
    )


def _admission(payload: CustomModelIn) -> AdmissionOut:
    """Parse and test a formula, mapping malformed input to the envelope."""
    key = payload.key.strip()
    try:
        check_key(key)
        formula = Formula(payload.expression)
        report = check_formula(key, payload.expression)
    except FormulaError as exc:
        raise ApiError(422, "invalid_formula", str(exc), field="expression") from exc
    except ValueError as exc:
        raise ApiError(422, "invalid_name", str(exc), field="key") from exc
    return AdmissionOut(
        key=key,
        expression=formula.expression,
        params=list(formula.params),
        admitted=report.admitted,
        checks=[
            AdmissionCheck(
                code=item.code,
                title=item.title,
                passed=item.passed,
                skipped=item.skipped,
                detail=item.detail,
            )
            for item in report.checks
        ],
    )


def _metric_rows(metrics: MetricSet) -> dict[str, dict[str, Any]]:
    """Metric set in the stored row shape used by the page builders."""
    shared = {
        "n_used": metrics.n_used,
        "n_total": metrics.n_total,
        "n_missing_pred": metrics.n_missing_pred,
        "n_ae_undefined": metrics.n_ae_undefined,
    }
    return {
        key: {"value": getattr(metrics, key), **shared}
        for key in ("mae", "ae", "mspe", "rmse", "r2")
    }


def _with_ensembles(detail: dict[str, Any]) -> dict[str, Any]:
    """Add the four ensembles to a stored rolling experiment, without persisting them.

    Members are the models of the experiment; weights at each step use earlier steps
    only (T4.1). Ranks are recomputed because the shared points and the field change.
    """
    results: dict[str, RollingResult] = {}
    for name, run in detail["runs"].items():
        points = []
        for row in run["predictions"]:
            ok = row["status"] == PredStatus.OK.value and row["point"] is not None
            points.append(
                RollingPoint(
                    row["index"] - 1,
                    float(row["actual"]),
                    IntervalForecast(
                        row["index"],
                        None,
                        None,
                        PredStatus.OK if ok else PredStatus.FAILED,
                        point=float(row["point"]) if ok else None,
                    ),
                    False,
                    FitStatus.OK,
                    None,
                    logpdf=row.get("logpdf"),
                )
            )
        metrics = compute_metrics(
            [p.actual for p in points], [p.forecast.point for p in points]
        )
        results[name] = RollingResult(tuple(points), metrics, None, {})
    combined = combine_all(results)
    results.update(combined)
    board = compare_rolling(results)
    runs: dict[str, Any] = {}
    for name, result in results.items():
        base = detail["runs"].get(name)
        metrics = {"all": _metric_rows(result.metrics)}
        if name in board.common:
            metrics["common"] = _metric_rows(board.common[name])
        if name in board.comparable:
            metrics["comparable"] = _metric_rows(board.comparable[name])
        runs[name] = {
            "status": base["status"] if base else FitStatus.OK.value,
            "metrics": metrics,
            "predictions": base["predictions"]
            if base
            else [
                {
                    "index": point.index,
                    "actual": point.actual,
                    "point": point.forecast.point,
                    "status": point.forecast.status.value,
                }
                for point in result.points
            ],
        }
    common = {
        "indices": list(board.indices),
        "ranks": board.ranks,
        "excluded": board.excluded,
        "comparable_indices": list(board.comparable_indices),
        "comparable_ranks": board.comparable_ranks,
    }
    return {**detail, "runs": runs, "common": common}


def _comparison_metrics(metrics: MetricSet) -> ComparisonMetrics:
    return ComparisonMetrics(
        mae=_finite(metrics.mae),
        ae=_finite(metrics.ae),
        mspe=_finite(metrics.mspe),
        rmse=_finite(metrics.rmse),
        r2=_finite(metrics.r2),
    )


def _audit_payload(report: AuditReport) -> Audit:
    try:
        best: str | None = report.best_single()[0]
    except ValueError:
        best = None  # no member covers half of the test segment
    return Audit(
        dataset=report.dataset,
        n_train=report.spec.n_train,
        n_test=report.spec.n_test,
        tail=report.spec.resolved_tail(),
        best_single=best,
        members=[
            AuditMember(
                model=name,
                n_used=metrics.n_used,
                n_total=metrics.n_total,
                metrics=_comparison_metrics(metrics),
            )
            for name, metrics in report.single.items()
        ],
        rows=[
            AuditRowOut(
                approach=row.approach,
                method=row.method,
                metrics=_comparison_metrics(row.metrics),
                n_used=row.metrics.n_used,
                weights=[
                    AuditWeight(model=name, weight=float(weight))
                    for name, weight in row.weights
                ],
                note=row.note,
            )
            for row in report.rows
        ],
    )


_REPORT_LOCK = Lock()


def _render_report(name: str) -> bytes:
    """Run the full pipeline once and return the single-file HTML report.

    pyplot keeps global state, so only one report is built at a time, without a GUI.
    """
    import matplotlib

    with _REPORT_LOCK:
        matplotlib.use("Agg", force=True)
        from reliabilitylab.report.html import write
        from reliabilitylab.report.pipeline import RunSpec, run

        with tempfile.TemporaryDirectory() as folder:
            report = run(RunSpec(name, out=Path(folder)))
            return write(report, Path(folder) / "report.html").read_bytes()


def _findings(items: Iterable[Finding | None]) -> list[FindingOut]:
    return [
        FindingOut(
            code=item.code,
            topic=item.topic,
            level=item.level,
            model=item.model,
            statement=item.statement,
            method=item.method,
            principle=item.principle,
        )
        for item in items
        if item is not None
    ]


def _experiment_findings(
    experiment_id: int, detail: dict[str, Any]
) -> list[Finding | None]:
    """Findings for one stored experiment, built from the page payloads."""
    runs = detail["runs"]
    comparison = _comparison_payload(experiment_id, detail)
    rolling = detail["mode"] == "rolling"
    if rolling:
        scope, label = comparison.scopes.common, "严格层"
        points = len(scope.indices)
        if points < 10 and len(comparison.scopes.comparable.indices) > points:
            scope, label = comparison.scopes.comparable, "可比层"
            points = len(scope.indices)
        scored = scope.models
    else:
        # Holdout stores no shared points: compare only models scored on every point.
        totals = {name: len(run["predictions"]) for name, run in runs.items()}
        scored = [
            row
            for row in comparison.scopes.all.models
            if totals.get(row.model) and row.n_used == totals[row.model]
        ]
        label = "留出评测中全部点都有预测的模型"
        points = max((row.n_used for row in scored), default=0)
    out: list[Finding | None] = list(
        accuracy_findings(
            [
                ModelScore(
                    row.model,
                    row.n_used,
                    row.metrics.mae,
                    row.metrics.rmse,
                    row.metrics.ae,
                    row.metrics.r2,
                )
                for row in scored
            ],
            points,
            scope=label,
        )
    )
    for name, run in runs.items():
        used = sum(
            point["status"] == "ok" and point["point"] is not None
            for point in run["predictions"]
        )
        out.append(coverage_finding(name, run["status"], used, len(run["predictions"])))
    for test in comparison.residual_tests:
        out.extend(
            residual_findings(
                test.model, test.n, test.ljung_box_p, test.ljung_box_lag, test.runs_z
            )
        )
    if rolling and detail["prequential_available"]:
        try:
            quality = _evaluate_prequential(experiment_id, detail, None)
        except ApiError:
            return out  # no model in this experiment has a predictive density
        for row in quality.models:
            u, y = row.u_plot, row.y_plot
            out.extend(
                calibration_findings(
                    row.model,
                    row.n,
                    None if u is None else (u.d, u.p_value, u.direction),
                    None if y is None else (y.d, y.p_value),
                )
            )
        out.append(
            likelihood_finding(
                {row.model: row.log_likelihood for row in quality.models},
                quality.common_steps,
            )
        )
    return out


def _assistant_context(
    experiment_id: int,
    session: Session,
    payload: AssistantRequest,
) -> tuple[str, bool]:
    """Reuse the experiment pages' computed data and apply the send-time options."""
    detail = _load_detail(session, experiment_id)
    question = payload.question
    comparison = _comparison_payload(experiment_id, detail)
    runs = _experiment_detail_payload(experiment_id, detail).runs
    dataset_name = detail["dataset"]
    dataset: dict[str, Any] = {"name": dataset_name}
    observed: list[dict[str, Any]] = []
    conclusions: list[dict[str, Any]] = []
    try:
        data, _, sha = _resolve_dataset(session, dataset_name)
    except ApiError:
        data = None
    else:
        if sha != detail["dataset_sha256"]:
            data = None
    if data is None:
        dataset["note"] = "当前数据与实验保存时的版本无法核对。"
        if payload.conclusion:
            conclusions.append({"note": dataset["note"]})
    else:
        eda = summarize(data)
        for key in (
            "kind",
            "unit",
            "n",
            "censored",
            "mean",
            "median",
            "cv",
            "outlier_count",
            "zero_indices",
            "divisible_by_60",
        ):
            dataset[key] = getattr(eda, key)
        if payload.include_observations:
            if isinstance(data, EventData):
                columns = ["失效序号", "累计时刻", "失效间隔"]
                rows = [
                    [i, float(time), float(interval)]
                    for i, (time, interval) in enumerate(
                        zip(data.times, data.intervals, strict=True), 1
                    )
                ]
            else:
                columns = ["区间序号", "左界", "右界", "失效数"]
                rows = [
                    [i, float(start), float(end), int(count)]
                    for i, (start, end, count) in enumerate(
                        zip(data.edges[:-1], data.edges[1:], data.counts, strict=True),
                        1,
                    )
                ]
            observed.append(
                {"columns": columns, **chart_points(rows, question, chart=1)}
            )
        if payload.conclusion:
            spec = payload.conclusion
            try:
                card = _conclusion_payload(
                    dataset_name,
                    data,
                    model=spec.model,
                    mission=spec.mission,
                    target_reliability=spec.target_reliability,
                    target_intensity=spec.target_intensity,
                    bootstrap=200,
                    seed=detail["seed"],
                )
                conclusions.append(
                    {
                        "result": card.model_dump(mode="json"),
                        "note": "结论卡基于同版本的全量观测，独立于留出或滚动排名。",
                    }
                )
            except ApiError as error:
                conclusions.append({"model": spec.model, "note": str(error)})

    figures = [
        {
            "label": "图 1",
            "title": "累计失效均值函数拟合 m(t)",
            "source": "fit_curves",
            "axes": ["累计时间", "累计失效数"],
            "legend": "实线为实际观测阶梯，虚线为模型均值曲线。",
        },
        {
            "label": "图 2",
            "title": "失效间隔点预测对比",
            "source": "point_forecasts",
            "axes": ["失效序号", "失效间隔"],
            "legend": "实线为实际间隔，虚线为预测；异常点按状态报告。",
        },
    ]
    fits, forecasts = [], []
    for row in runs:
        if row.curve is not None:
            fits.append(
                {
                    "model": row.model,
                    "columns": ["累计时间", "累计失效均值"],
                    **chart_points(
                        list(zip(row.curve.t, row.curve.m, strict=True)),
                        question,
                        chart=1,
                    ),
                }
            )
        else:
            fits.append({"model": row.model, "note": row.curve_note})
        points = detail["runs"][row.model]["predictions"]
        columns = [
            "失效序号",
            "点预测",
            "中位数",
            "均值",
            "预测状态",
            "口径",
            "拟合状态",
            "原因",
        ]
        point_rows = [
            [
                p["index"],
                _finite(p["point"]),
                _finite(p["median"]),
                _finite(p["mean"]),
                p["status"],
                p["basis"],
                p["fit_status"],
                p["reason"],
            ]
            for p in points
        ]
        if payload.include_observations:
            columns.append("实测间隔")
            for values, point in zip(point_rows, points, strict=True):
                values.append(_finite(point["actual"]))
        forecasts.append(
            {
                "model": row.model,
                "columns": columns,
                **chart_points(point_rows, question, chart=2),
            }
        )
    scopes = comparison.scopes
    scoring = [
        {
            "scope": key,
            "label": label,
            "n_common_points": None
            if key == "all" or detail["mode"] != "rolling"
            else len(scope.indices),
            "models": [item.model for item in scope.models],
        }
        for key, label, scope in (
            ("all", "各模型有效点", scopes.all),
            ("common", "严格层", scopes.common),
            ("comparable", "可比层", scopes.comparable),
        )
    ]
    errors = [
        {
            "scope": key,
            "model": curve.model,
            "columns": ["失效序号", "累计绝对误差"],
            **chart_points(
                list(zip(scope.indices, curve.values, strict=True)), question
            ),
        }
        for key, scope in (("common", scopes.common), ("comparable", scopes.comparable))
        for curve in scope.cumulative_abs_error
    ]
    diagnostics: list[dict[str, Any]] = []
    if detail["mode"] == "rolling" and detail["prequential_available"]:
        try:
            quality = _evaluate_prequential(experiment_id, detail, None)
        except ApiError:
            pass
        else:
            for model in quality.models:
                item = model.model_dump(mode="json")
                for key in ("u_plot", "y_plot"):
                    if item[key]:
                        item[key].update(chart_points(item[key]["points"], question))
                diagnostics.append(item)
            diagnostics.append(
                {
                    "common_steps": quality.common_steps,
                    "reference": quality.plr.reference,
                    "plr_matrix": [
                        item.model_dump(mode="json") for item in quality.plr_matrix
                    ],
                    "plr_curves": [
                        {
                            "model": curve.model,
                            **chart_points(
                                list(zip(curve.steps, curve.values, strict=True)),
                                question,
                            ),
                        }
                        for curve in quality.plr.curves
                    ],
                }
            )
    findings = [
        asdict(item) for item in _experiment_findings(experiment_id, detail) if item
    ]
    ranked = scopes.comparable.models or scopes.all.models
    sections = {
        "metric_rankings": metric_rankings(
            [row.model_dump(mode="json") for row in ranked]
        ),
        "experiment": [
            {
                "mode": detail["mode"],
                "spec": detail["spec"],
                "seed": detail["seed"],
                "dataset": dataset,
                "status": detail["status"],
                "include_observations": payload.include_observations,
                "conclusion_requested": payload.conclusion is not None,
            }
        ],
        "figures": figures,
        "scoring": scoring,
        "excluded_models": [
            item.model_dump(mode="json") for item in comparison.excluded
        ],
        "residual_tests": [
            item.model_dump(mode="json") for item in comparison.residual_tests
        ],
    }
    chart_sections = {
        "fit_curves": fits,
        "point_forecasts": forecasts,
        "observation_series": observed,
        "prediction_diagnostics": diagnostics,
        "cumulative_errors": errors,
    }
    model_names = {
        row.model.upper()
        for row in runs
        if re.search(
            rf"(?<![A-Z0-9]){re.escape(row.model.upper())}(?![A-Z0-9])",
            question.upper(),
        )
    }
    if model_names:
        for rows in chart_sections.values():
            rows.sort(
                key=lambda item: str(item.get("model", "")).upper() not in model_names
            )
    focus = chart_focus(question)
    if focus == 1:
        priority = ("fit_curves", "observation_series")
    elif focus == 2:
        priority = ("point_forecasts", "observation_series")
    else:
        priority = ("prediction_diagnostics",)
    sections.update((key, chart_sections.pop(key)) for key in priority)
    sections.update(chart_sections)
    return build_context(
        runs=[row.model_dump(mode="json", exclude={"curve"}) for row in runs],
        rankings=[
            {
                "scope": key,
                "rank_by": "MAE",
                **row.model_dump(mode="json"),
            }
            for key in ("all", "common", "comparable")
            for row in getattr(scopes, key).models
        ],
        findings=findings,
        conclusions=conclusions,
        sections=sections,
    )


def _conclusion_payload(
    name: str,
    data: EventData | GroupedData,
    *,
    model: str,
    mission: float,
    target_reliability: float | None,
    target_intensity: float | None,
    bootstrap: int,
    seed: int,
) -> Conclusion:
    """Run the H4 card on all observations, mapping failures to the envelope."""
    if not isinstance(data, EventData):
        raise ApiError(422, "not_applicable", "结论卡只支持事件数据", field="name")
    key = model.strip().upper()
    if key not in CONCLUSION_MODELS:
        raise ApiError(
            422,
            "unsupported_model",
            f"{model} 不在结论卡能力表内；只支持 JM、GO、MO、ISS",
            field="model",
        )
    if not math.isfinite(mission) or mission <= 0:
        raise ApiError(422, "invalid_parameter", "mission 必须为正", field="mission")
    if not 1 <= bootstrap <= 1000:
        raise ApiError(
            422,
            "invalid_parameter",
            "bootstrap 次数须在 1–1000 之间",
            field="bootstrap",
        )
    if target_reliability is not None and not 0 < target_reliability < 1:
        raise ApiError(
            422,
            "invalid_parameter",
            "target_reliability 必须在 (0, 1) 内",
            field="target_reliability",
        )
    if target_intensity is not None and target_intensity <= 0:
        raise ApiError(
            422,
            "invalid_parameter",
            "target_intensity 必须为正",
            field="target_intensity",
        )
    try:
        card = conclusion_card(
            data,
            key,
            mission=mission,
            dataset=name,
            target_reliability=target_reliability,
            target_intensity=target_intensity,
            bootstrap=bootstrap,
            seed=seed,
        )
    except ValueError as exc:
        message = str(exc)
        code = "fit_not_ok" if "不出结论卡" in message else "invalid_parameter"
        raise ApiError(422, code, message, field="model") from exc
    return Conclusion(
        dataset=card.dataset,
        model=card.model,
        status=card.status,
        n=card.n,
        end_time=card.end_time,
        censored=card.censored,
        mission=card.mission,
        target_reliability=card.target_reliability,
        target_intensity=card.target_intensity,
        quantities=[
            ConclusionQuantity(
                key=item.key,
                label=item.label,
                unit=item.unit,
                value=_finite(item.value),
                delta=None
                if item.delta is None
                else QuantityInterval(
                    lower=_finite(item.delta[0]), upper=_finite(item.delta[1])
                ),
                bootstrap=None
                if item.bootstrap is None
                else QuantityInterval(
                    lower=_finite(item.bootstrap[0]), upper=_finite(item.bootstrap[1])
                ),
                note=item.note,
            )
            for item in card.quantities
        ],
        bootstrap=BootstrapInfo(
            b=card.bootstrap_b,
            failed=card.bootstrap_failed,
            seed=card.seed,
            reliable=card.bootstrap_failed / card.bootstrap_b <= 0.2,
            elapsed_s=card.bootstrap_elapsed_s,
        ),
        assumptions=list(card.assumptions),
        warnings=list(card.warnings),
        findings=_findings(release_findings(card)),
    )


def _engine(request: Request) -> Engine:
    """Return the configured engine, creating it on first use."""
    engine: Engine | None = getattr(request.app.state, "engine", None)
    if engine is not None:
        return engine
    try:
        engine = create_engine(Settings().database_url, pool_pre_ping=True)
    except Exception as exc:  # missing DATABASE_URL or invalid settings
        raise HTTPException(503, f"数据库未配置：{exc}") from exc
    request.app.state.engine = engine
    return engine


def get_session(request: Request) -> Iterator[Session]:
    """Yield one transaction-owning session per request."""
    with Session(_engine(request)) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
LimitParam = Annotated[int, Query(ge=1, le=100, description="最多返回条数")]
ModelFilter = Annotated[str | None, Query(description="按模型过滤，例如 jm")]


def _supports_grouped(key: str, registry: dict) -> bool:
    return key in ("go", "iss") or isinstance(registry[key](), FormulaNHPP)


def _formula_snapshot(expression: str, source: str, source_detail: dict | None) -> dict:
    return {
        "expression": expression,
        "sha256": hashlib.sha256(expression.encode("utf-8")).hexdigest(),
        "source": source,
        "source_detail": source_detail,
    }


def _advice_job_out(state: JobState) -> ModelAdviceJob:
    return ModelAdviceJob(
        id=state.id,
        status=state.status,
        stage=state.model,
        done=state.done,
        total=state.total,
        cancel_requested=state.cancel_requested,
        error=state.error,
        result=state.advice,
    )


def _stored_advice_model(row: CustomModel) -> StoredAdviceModel:
    return StoredAdviceModel.model_validate(row, from_attributes=True)


def _experiment_spec(payload: ExperimentRequest, session: Session) -> ExperimentSpec:
    """Validate a request against the registry and build a core specification."""
    if payload.dataset not in set(dataset_names(session)):
        raise HTTPException(422, f"未知数据集：{payload.dataset}")
    _sync_custom(session)
    registry = model_registry()
    names = [name.strip().lower() for name in payload.models]
    if any(not name for name in names):
        raise HTTPException(422, "models 不能包含空名称")
    if len(names) != len(set(names)):
        raise HTTPException(422, "models 不能包含重复项")
    unknown = [name for name in names if name not in registry]
    if unknown:
        raise HTTPException(422, f"未知模型：{', '.join(unknown)}")
    try:
        data, _source, _sha = _resolve_dataset(session, payload.dataset)
    except ApiError:
        raise
    except ValueError as exc:
        raise HTTPException(422, f"数据集读取失败：{exc}") from exc
    grouped = isinstance(data, GroupedData)
    if grouped and any(not _supports_grouped(key, registry) for key in names):
        raise HTTPException(422, "分组评测支持 GO、ISS 和已准入的公式模型")
    n = len(data.counts) if grouped else data.n
    if payload.mode == "holdout":
        if payload.n_train is None or payload.n_test is None:
            raise HTTPException(422, "holdout 模式需要 n_train 与 n_test")
        if (
            payload.n_train < 1
            or payload.n_test < 1
            or payload.n_train + payload.n_test > n
        ):
            raise HTTPException(422, f"窗口越界：需满足 n_train + n_test ≤ {n}")
        if payload.rolling is not None:
            raise HTTPException(422, "holdout 模式不接受 rolling 参数")
        rolling = None
    else:
        if payload.n_train is not None or payload.n_test is not None:
            raise HTTPException(422, "rolling 模式不接受 n_train 或 n_test")
        rolling = RollingSpec(
            start=payload.rolling.start
            if payload.rolling and payload.rolling.start is not None
            else max(math.ceil(n / 2), 20),
            refit_every=payload.rolling.refit_every if payload.rolling else 1,
            end=payload.rolling.end if payload.rolling else None,
        )
        start = (
            rolling.start if rolling.start is not None else max(math.ceil(n / 2), 20)
        )
        end = rolling.end if rolling.end is not None else n
        if not 1 <= start < end <= n:
            raise HTTPException(422, f"窗口越界：需满足 1 ≤ start < end ≤ {n}")
    snapshots = {}
    for name in names:
        row = session.get(CustomModel, name)
        if row is not None:
            snapshots[name] = _formula_snapshot(
                row.expression, row.source, row.source_detail
            )
    return ExperimentSpec(
        dataset=payload.dataset,
        formula_snapshots=snapshots,
        evaluation_target="interval_failure_count" if grouped else "failure_interval",
        models=tuple(names),
        mode=payload.mode,
        n_train=payload.n_train,
        n_test=payload.n_test,
        rolling=rolling,
        tune=payload.tune,
        seed=payload.seed,
        holdout_mode=payload.holdout_mode,
    )


def _run(
    spec: ExperimentSpec,
    source: str,
    data: EventData | GroupedData,
    sha256: str,
    on_progress: Callable[[Progress], None] | None = None,
) -> ExperimentResult:
    """Run one validated specification, recording what diagnostics need."""
    record = spec.mode == "rolling" and isinstance(data, EventData)
    injected = {} if source == "builtin" else {"data": data, "sha256": sha256}
    return run_experiment(
        spec,
        record_logpdf=record,
        record_prequential=record,
        on_progress=on_progress,
        **injected,
    )


def _save(session: Session, result: ExperimentResult) -> int:
    """Persist a finished run in one transaction; ``ValueError`` explains a refusal."""
    try:
        experiment_id = save_experiment(session, result)
        session.commit()
    except ValueError as exc:
        session.rollback()
        message = str(exc)
        if "dataset not imported" in message:
            message = (
                f"数据集尚未导入，请先运行 import_datasets（{result.spec.dataset}）"
            )
        raise ValueError(f"实验无法保存：{message}") from exc
    return experiment_id


def _job_out(state: JobState) -> JobOut:
    return JobOut(
        id=state.id,
        dataset=state.dataset,
        mode=state.mode,
        models=list(state.models),
        status=state.status,
        done=state.done,
        total=state.total,
        model=state.model,
        created_at=state.created_at,
        started_at=state.started_at,
        finished_at=state.finished_at,
        experiment_id=state.experiment_id,
        error=state.error,
        cancel_requested=state.cancel_requested,
    )


def _summary(experiment_id: int, data: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": experiment_id,
        "dataset": data["dataset"],
        "mode": data["mode"],
        "status": data["status"],
        "seed": data["seed"],
        "git_commit": data["git_commit"],
        "started_at": data["started_at"],
        "finished_at": data["finished_at"],
    }


def _curve_note(run: dict[str, Any]) -> str | None:
    """Explain a missing curve by its real cause, not by a blanket message.

    A failed or boundary fit is a different statement from "this model has no mean
    function", and the red line requires the former to be reported explicitly.
    """
    if run.get("curve") is not None:
        return None
    status = str(run.get("status", ""))
    if status and status != "ok":
        return f"拟合状态 {status}：曲线不可用，见逐点预测"
    return "模型没有解析均值函数，见逐点预测"


def _run_detail(name: str, run: dict[str, Any]) -> RunDetail:
    metrics = {
        scope: {
            metric: MetricValue(
                value=_finite(item["value"]),
                n_used=item["n_used"],
                n_total=item["n_total"],
                n_missing_pred=item["n_missing_pred"],
                n_ae_undefined=item["n_ae_undefined"],
            )
            for metric, item in values.items()
        }
        for scope, values in run["metrics"].items()
    }
    return RunDetail(
        model=name,
        status=run["status"],
        params=_finite_map(run["params"]) or {},
        std_err=_finite_map(run["std_err"]),
        log_lik=_finite(run["log_lik"]),
        aic=_finite(run["aic"]),
        elapsed_s=_finite(run["elapsed_s"]),
        warnings=list(run["warnings"]),
        solver=run["solver"],
        n_obs=run["n_obs"],
        tuning=run["tuning"],
        metrics=metrics,
        n_predictions=len(run["predictions"]),
        curve=None if run.get("curve") is None else Curve(**run["curve"]),
        curve_note=_curve_note(run),
    )


def assistant_settings() -> AssistantSettings:
    """Resolve configuration only on assistant requests."""
    return AssistantSettings()


def create_app(engine: Engine | None = None) -> FastAPI:
    """Build the application; tests inject an in-memory engine."""
    jobs = JobManager()

    @asynccontextmanager
    async def lifespan(_application: FastAPI) -> AsyncIterator[None]:
        yield
        jobs.close()

    application = FastAPI(
        title="ReliabilityLab API",
        version="0.3.1",
        description=(
            "软件可靠性分析平台的 REST 接口：数据集（含上传）、趋势与模型推荐、"
            "模型注册表、实验运行与持久化结果，以及 Web 对比页、诊断页、结论卡页所需的"
            "对比、预测质量、剖面似然与结论卡。"
            "NaN 和 inf 一律序列化为 null，并保留 status。"
        ),
        lifespan=lifespan,
    )
    application.state.engine = engine

    @application.exception_handler(ApiError)
    def _api_error(_request: Request, exc: ApiError) -> JSONResponse:
        """Serialize failures with the fixed envelope new endpoints promise."""
        return JSONResponse(status_code=exc.status_code, content=exc.payload())

    @application.exception_handler(RequestValidationError)
    async def _request_error(request: Request, exc: RequestValidationError) -> Response:
        """Use the validation envelope promised by the number-check endpoint."""
        endpoint = request.scope.get("endpoint")
        if endpoint in (
            find_annotations,
            create_annotation,
            change_annotation,
            remove_annotation,
        ):
            return _api_error(
                request, ApiError(422, "invalid_annotation", "批注请求无效")
            )
        if endpoint is export_talk:
            return _api_error(
                request, ApiError(422, "invalid_talk_target", "导出目标无效")
            )
        if endpoint is create_simulation_job:
            return _api_error(
                request,
                ApiError(
                    422, "invalid_simulation_request", "模拟请求格式或数值范围不合法"
                ),
            )
        if request.scope.get("endpoint") in (
            create_model_advice_job,
            select_advised_model,
        ):
            return _api_error(
                request,
                ApiError(422, "invalid_model_advice", "模型推荐或选定请求格式无效"),
            )
        if request.scope.get("endpoint") is experiment_assistant:
            return _api_error(
                request,
                ApiError(
                    422, "invalid_assistant_question", "问题无效", field="question"
                ),
            )
        if request.scope.get("endpoint") is not experiment_check_text:
            return await request_validation_exception_handler(request, exc)
        too_long = any(
            item["type"] == "string_too_long" and item["loc"] == ("body", "text")
            for item in exc.errors()
        )
        if too_long:
            error = ApiError(
                422,
                "text_too_long",
                f"核对文本超过 {MAX_CHECK_TEXT_LENGTH} 个字符",
                field="text",
            )
        else:
            error = ApiError(422, "invalid_check_text", "文本核对请求格式无效")
        return _api_error(request, error)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=FRONTEND_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    chart_pages = {
        "dataset": (
            ("cumulative", "累计失效阶梯图", {"data", "selection"}),
            ("observations", "失效间隔或分组计数", set()),
            ("laplace", "滚动 Laplace 因子检验曲线", {"trend"}),
            ("mean_interval", "算术平均失效间隔曲线", set()),
        ),
        "experiment": (
            ("fit", "累计失效均值函数拟合", set()),
            ("prediction", "失效间隔点预测对比", set()),
        ),
    }
    annotation_description = (
        "dataset 支持 cumulative、observations、laplace、mean_interval；"
        "experiment 支持 fit、prediction。object_kind 须与 page 一致。"
    )
    invalid_note = {
        "model": ErrorResponse,
        "description": "无效页面、图表、对象标识或正文。code = invalid_annotation",
    }
    missing_target = {
        "model": ErrorResponse,
        "description": "未找到目标。code = unknown_dataset / unknown_experiment",
    }
    missing_note = {
        "model": ErrorResponse,
        "description": "未找到批注。code = unknown_annotation",
    }

    def note_target(page, chart, kind, key) -> ChartTarget:
        charts = chart_pages.get(page, ())
        if page != kind or chart not in {chart_id for chart_id, _, _ in charts}:
            raise ApiError(422, "invalid_annotation", "图表、页面或对象类型不匹配")
        if kind == "experiment" and not (
            key.isascii() and key.isdecimal() and 0 < int(key) <= 2147483647
        ):
            raise ApiError(422, "invalid_annotation", "实验标识必须为正整数")
        return ChartTarget(
            page, chart, kind, str(int(key)) if kind == "experiment" else key
        )

    def ensure_note_dataset(session, name):
        if name not in list_datasets() and not session.scalar(
            select(Dataset.id).where(Dataset.name == name)
        ):
            raise ApiError(404, "unknown_dataset", f"未知数据集：{name}")

    @application.get(
        "/annotations",
        tags=["annotations"],
        summary="读取图表批注",
        description=annotation_description,
        responses={422: invalid_note},
    )
    def find_annotations(
        session: SessionDep,
        page: AnnotationPage,
        chart: AnnotationChart,
        object_kind: AnnotationPage,
        object_id: Annotated[str, Query(min_length=1, max_length=100)],
    ) -> list[AnnotationOut]:
        target = note_target(page, chart, object_kind, object_id)
        return [
            AnnotationOut.model_validate(note)
            for note in list_annotations(session, target)
        ]

    @application.post(
        "/annotations",
        tags=["annotations"],
        status_code=201,
        summary="新增图表批注",
        description=annotation_description,
        responses={404: missing_target, 422: invalid_note},
    )
    def create_annotation(
        payload: AnnotationCreate, session: SessionDep
    ) -> AnnotationOut:
        target = note_target(
            payload.page, payload.chart, payload.object_kind, payload.object_id
        )
        if target.object_kind == "dataset":
            ensure_note_dataset(session, target.object_id)
        elif session.get(Experiment, int(target.object_id)) is None:
            raise ApiError(404, "unknown_experiment", "未找到实验")
        note = AnnotationOut.model_validate(
            add_annotation(session, target, payload.body)
        )
        session.commit()
        return note

    @application.patch(
        "/annotations/{note_id}",
        tags=["annotations"],
        summary="修改批注正文",
        responses={404: missing_note, 422: invalid_note},
    )
    def change_annotation(
        note_id: int, payload: AnnotationUpdate, session: SessionDep
    ) -> AnnotationOut:
        try:
            note = AnnotationOut.model_validate(
                update_annotation(session, note_id, payload.body)
            )
        except LookupError as exc:
            raise ApiError(404, "unknown_annotation", "未找到批注") from exc
        session.commit()
        return note

    @application.delete(
        "/annotations/{note_id}",
        tags=["annotations"],
        status_code=204,
        summary="删除批注",
        responses={404: missing_note, 422: invalid_note},
    )
    def remove_annotation(note_id: int, session: SessionDep) -> Response:
        try:
            delete_annotation(session, note_id)
        except LookupError as exc:
            raise ApiError(404, "unknown_annotation", "未找到批注") from exc
        session.commit()
        return Response(status_code=204)

    @application.get(
        "/export/talk",
        tags=["annotations"],
        summary="下载 Markdown 答辩讲稿",
        description="按页面顺序导出图表、原样系统解读和本人批注。至少指定数据集或实验。",
        response_class=Response,
        responses={
            200: {
                "content": {"text/markdown": {"schema": {"type": "string"}}},
                "headers": {"Content-Disposition": {"schema": {"type": "string"}}},
            },
            404: missing_target,
            422: {
                "model": ErrorResponse,
                "description": "无效导出目标。code = invalid_talk_target",
            },
        },
    )
    def export_talk(
        session: SessionDep,
        dataset: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
        experiment: Annotated[int | None, Query(ge=1, le=2147483647)] = None,
    ) -> Response:
        if dataset is None and experiment is None:
            raise ApiError(422, "invalid_talk_target", "至少指定数据集或实验")
        sections = []
        if dataset is not None:
            ensure_note_dataset(session, dataset)
            sections.append(
                ("dataset", dataset, dataset_insights(dataset, session).findings)
            )
        if experiment is not None:
            detail = _load_detail(session, experiment)
            if dataset is not None and detail["dataset"] != dataset:
                raise ApiError(422, "invalid_talk_target", "数据集与实验不对应")
            findings = _findings(_experiment_findings(experiment, detail))
            sections.append(("experiment", str(experiment), findings))

        charts = []
        for page, key, findings in sections:
            for chart, title, topics in chart_pages[page]:
                statements = tuple(
                    item.statement
                    for item in findings
                    if (page == "experiment" and chart == "prediction")
                    or item.topic in topics
                )
                notes = list_annotations(session, note_target(page, chart, page, key))
                charts.append(
                    TalkChart(
                        "数据" if page == "dataset" else "实验",
                        title,
                        statements,
                        tuple(note.body for note in notes),
                    )
                )
        return Response(
            render_talk(charts),
            media_type="text/markdown",
            headers={
                "Content-Disposition": 'attachment; filename="reliabilitylab-talk.md"'
            },
        )

    @application.get(
        "/survey",
        tags=["survey"],
        response_model=SurveySnapshot,
        summary="读取已生成的多数据集评测",
        description=(
            "读取 RLAB_SURVEY_DIR 中的 survey.csv。"
            "在仓库根目录运行 rlab survey 默认写入 reports/survey，"
            "API 默认读取同一目录。"
            "若使用 --out 或从其他目录运行，请将 API 的 RLAB_SURVEY_DIR 设为输出目录的"
            "绝对路径。请求不会触发拟合或评测。"
        ),
        responses={
            404: {
                "model": ErrorResponse,
                "description": "尚无报告。code = survey_not_found",
            },
            500: {
                "model": ErrorResponse,
                "description": "无法读取报告。code = invalid_survey",
            },
        },
    )
    def survey_snapshot() -> SurveySnapshot:
        """Read the published CSV without running any models."""
        try:
            return read_survey(SurveySettings().rlab_survey_dir / "survey.csv")
        except FileNotFoundError as exc:
            raise ApiError(404, "survey_not_found", "请先运行 rlab survey") from exc
        except (csv.Error, OSError, ValueError) as exc:
            raise ApiError(
                500, "invalid_survey", "横向报告无法读取，请重新生成"
            ) from exc

    @application.get(
        "/health",
        response_model=HealthResponse,
        responses={503: {"model": HealthResponse}},
        tags=["system"],
        summary="服务与数据库状态",
    )
    def health(request: Request):
        """Probe the service and the configured database."""
        try:
            with _engine(request).connect() as connection:
                connection.execute(text("SELECT 1"))
        except Exception as exc:  # noqa: BLE001 - health reports any database failure
            payload = HealthResponse(
                status="degraded", database="unavailable", detail=str(exc)
            )
            return JSONResponse(status_code=503, content=payload.model_dump())
        return HealthResponse(status="ok", database="ok")

    @application.get(
        "/datasets",
        response_model=list[DatasetSummary],
        tags=["datasets"],
        summary="数据集列表",
    )
    def datasets(session: SessionDep) -> list[DatasetSummary]:
        """List registry and uploaded datasets with sample size, unit and trend."""
        builtin = list_datasets()
        rows = []
        for name in builtin:
            report = cached_summary(name, dataset_sha256(name))
            rows.append(
                DatasetSummary(
                    name=name,
                    data_kind=report.kind,
                    unit=report.unit,
                    n_failures=report.n,
                    censored=report.censored,
                    trend=report.verdict.category.value,
                    recommended_families=list(report.verdict.recommended_families),
                    source="builtin",
                )
            )
        stored = set(session.scalars(select(Dataset.name)).all()) - set(builtin)
        for name in sorted(stored):
            try:
                data = load_stored_dataset(session, name)
            except ValueError:
                continue
            report = summarize(data)
            rows.append(
                DatasetSummary(
                    name=name,
                    data_kind=report.kind,
                    unit=report.unit,
                    n_failures=report.n,
                    censored=report.censored,
                    trend=report.verdict.category.value,
                    recommended_families=list(report.verdict.recommended_families),
                    source="upload",
                )
            )
        return rows

    @application.get(
        "/datasets/{name}",
        response_model=DatasetDetail,
        tags=["datasets"],
        summary="数据集详情与趋势判定",
        responses={
            422: {
                "model": ErrorResponse,
                "description": "未知数据集或数据无法读取（code = unknown_dataset）",
            }
        },
    )
    def dataset_detail(name: str, session: SessionDep) -> DatasetDetail:
        """Return metadata, EDA summary, rolling Laplace statistics and reasons."""
        data, source, _sha = _resolve_dataset(session, name)
        return _dataset_detail(name, data, source)

    @application.post(
        "/datasets",
        response_model=DatasetDetail,
        status_code=201,
        tags=["datasets"],
        summary="上传数据集",
        responses={
            409: {
                "model": ErrorResponse,
                "description": "名称与已有数据集重复（code = duplicate_name）",
            },
            413: {
                "model": ErrorResponse,
                "description": (
                    "文件超过 1 MB 或行数超过 10000"
                    "（code = file_too_large / too_many_rows）"
                ),
            },
            422: {
                "model": ErrorResponse,
                "description": (
                    "校验失败：非数字、负数、失效时刻不单调、空文件、编码错误等"
                ),
            },
            500: {
                "model": ErrorResponse,
                "description": "存储故障（code = storage_error）",
            },
        },
    )
    async def upload_dataset(
        session: SessionDep,
        file: Annotated[UploadFile, File(description="UTF-8 CSV，≤ 1 MB、≤ 10000 行")],
        name: Annotated[
            str,
            Form(
                description="小写字母、数字、下划线或连字符，1–40 字符",
                json_schema_extra={
                    "pattern": r"^[a-z0-9_-]{1,40}$",
                    "maxLength": 40,
                },
            ),
        ],
        data_kind: Annotated[
            str, Form(description="interfailure_times / failure_times / grouped_counts")
        ],
        unit: Annotated[
            str,
            Form(
                description="时间单位标签，仅用于展示",
                json_schema_extra={"maxLength": 20},
            ),
        ],
        end_time: Annotated[
            float | None, Form(description="右删失的观测截止时刻")
        ] = None,
        column: Annotated[
            int | None, Form(description="多列文件中要用的列，从 0 开始")
        ] = None,
    ) -> DatasetDetail:
        """Validate a CSV with the core rules, store it verbatim and return its detail.

        Parsing and validation reuse ``reliabilitylab.data.io`` and the data
        contracts; nothing is corrected, sorted or smoothed before storage.
        """
        if not NAME_PATTERN.fullmatch(name):
            raise ApiError(
                422,
                "invalid_name",
                "名称须匹配 ^[a-z0-9_-]{1,40}$",
                field="name",
            )
        if name in set(dataset_names(session)):
            raise ApiError(409, "duplicate_name", f"数据集已存在：{name}", field="name")
        if data_kind not in {
            DataKind.INTERFAILURE_TIMES,
            DataKind.FAILURE_TIMES,
            DataKind.GROUPED_COUNTS,
        }:
            raise ApiError(
                422,
                "unsupported_data_kind",
                f"不支持的 data_kind：{data_kind}",
                field="data_kind",
            )
        content, text = await _read_upload(file)
        values = _read_table(text, DataKind(data_kind), column).values
        data = _build_data(values, data_kind, unit, end_time)
        digest = hashlib.sha256(content).hexdigest()
        try:
            store_uploaded_dataset(
                session,
                name=name,
                data=data,
                sha256=digest,
                notes=f"上传文件 {file.filename or 'upload.csv'}；原始数值未修改",
            )
            session.commit()
        except IntegrityError as exc:
            # The pre-check above handles the normal case; this is a race on the
            # unique name constraint.
            session.rollback()
            raise ApiError(
                409,
                "duplicate_name",
                f"数据集已存在：{name}",
                field="name",
                detail=str(exc),
            ) from exc
        except SQLAlchemyError as exc:
            session.rollback()
            raise ApiError(
                500,
                "storage_error",
                "数据集写入失败，请检查数据库后重试",
                field=None,
                detail=f"{type(exc).__name__}: {exc}",
            ) from exc
        return _dataset_detail(name, data, "upload")

    @application.delete(
        "/datasets/{name}",
        tags=["datasets"],
        status_code=204,
        summary="删除上传的数据集",
        description="只能删除上传的数据集，批注一并删除。已有实验使用时默认拒绝；"
        "with_experiments=true 时连同这些实验一起删除。",
        responses={
            404: {
                "model": ErrorResponse,
                "description": "未知数据集（code = unknown_dataset）",
            },
            409: {
                "model": ErrorResponse,
                "description": "内置数据集或已被实验使用"
                "（code = builtin_dataset / dataset_in_use）",
            },
        },
    )
    def delete_dataset(
        name: str,
        session: SessionDep,
        with_experiments: Annotated[
            bool, Query(description="同时删除使用该数据集的实验")
        ] = False,
    ) -> Response:
        """Remove an uploaded dataset so that its name can be used again."""
        try:
            delete_uploaded_dataset(session, name, with_experiments=with_experiments)
        except PermissionError as exc:
            raise ApiError(
                409, "builtin_dataset", f"内置数据集不能删除：{name}", field="name"
            ) from exc
        except LookupError as exc:
            raise ApiError(
                404, "unknown_dataset", f"未知数据集：{name}", field="name"
            ) from exc
        except DatasetInUseError as exc:
            raise ApiError(409, "dataset_in_use", str(exc), field="name") from exc
        session.commit()
        return Response(status_code=204)

    @application.post(
        "/datasets/preview",
        response_model=UploadPreview,
        tags=["datasets"],
        summary="预览待上传的文件（不保存）",
        responses={
            413: {"model": ErrorResponse, "description": "文件过大或行数过多"},
            422: {"model": ErrorResponse, "description": "无法解析"},
        },
    )
    async def preview_dataset(
        file: Annotated[UploadFile, File(description="UTF-8 CSV")],
        column: Annotated[
            int | None, Form(description="多列文件中要用的列，从 0 开始")
        ] = None,
        unit: Annotated[str, Form(description="时间单位标签")] = "time",
    ) -> UploadPreview:
        """Show the table, suggest a data kind and check each kind; store nothing."""
        _content, text = await _read_upload(file)
        return _preview(text, column, unit.strip() or "time")

    @application.get(
        "/datasets/{name}/health",
        response_model=Insights,
        tags=["datasets"],
        summary="数据体检",
        responses={
            422: {
                "model": ErrorResponse,
                "description": "未知数据集（code = unknown_dataset）",
            },
        },
    )
    def dataset_health(name: str, session: SessionDep) -> Insights:
        """What the observations can and cannot support; nothing is changed."""
        data, _source, _sha = _resolve_dataset(session, name)
        return Insights(findings=_findings(health_findings(data)))

    @application.get(
        "/datasets/{name}/observations",
        response_model=Observations,
        tags=["datasets"],
        summary="原始观测",
        responses={
            422: {
                "model": ErrorResponse,
                "description": "未知数据集或数据无法读取（code = unknown_dataset）",
            }
        },
    )
    def dataset_observations(name: str, session: SessionDep) -> Observations:
        """Return the observations the web pages need for plotting."""
        data, _source, _sha = _resolve_dataset(session, name)
        if isinstance(data, EventData):
            return Observations(
                dataset=name,
                data_kind=data.meta.data_kind.value,
                unit=data.unit,
                end_time=float(data.end_time) if data.meta.censored else None,
                events=[
                    EventObservation(
                        index=index, time=float(time), interval=float(interval)
                    )
                    for index, (time, interval) in enumerate(
                        zip(data.times, data.intervals, strict=True), 1
                    )
                ],
                groups=None,
            )
        return Observations(
            dataset=name,
            data_kind=data.meta.data_kind.value,
            unit=data.unit,
            end_time=None,
            events=None,
            groups=[
                GroupObservation(
                    index=index,
                    t_start=float(data.edges[index - 1]),
                    t_end=float(data.edges[index]),
                    count=int(count),
                )
                for index, count in enumerate(data.counts, 1)
            ],
        )

    @application.get(
        "/datasets/{name}/recommendation",
        response_model=Recommendation,
        tags=["datasets"],
        summary="模型推荐（全量数据，探索性）",
        responses={
            422: {
                "model": ErrorResponse,
                "description": "未知数据集或数据无法读取（code = unknown_dataset）",
            }
        },
    )
    def dataset_recommendation(name: str, session: SessionDep) -> Recommendation:
        """Run the four-step recommendation on the full data (exploratory)."""
        data, source, sha = _resolve_dataset(session, name)
        advice = cached_recommendation(name, source, sha, data)
        verdict = advice.trend
        return Recommendation(
            dataset=name,
            scope=advice.scope,
            n_used=advice.n_used,
            trend=TrendInfo(
                category=verdict.category.value,
                reasons=list(verdict.reasons),
                recommended_families=list(verdict.recommended_families),
                threshold=verdict.threshold,
                peak_u=_finite(verdict.peak_u),
                peak_k=verdict.peak_k,
                segment_u=_finite(verdict.segment_u),
            ),
            mean_test=MeanTest(
                direction=advice.mean_test.direction,
                relative_change=_finite(advice.mean_test.relative_change),
                consistent=advice.mean_test.consistent,
                note=advice.mean_test.note,
            ),
            confidence=advice.confidence,
            recommended=[
                RecommendedModel(
                    model=item.model, role=item.role, reasons=list(item.reasons)
                )
                for item in advice.recommended
            ],
            not_recommended=[
                RejectedModel(model=item.model, reasons=list(item.reasons))
                for item in advice.not_recommended
            ],
            evidence=[
                RecommendationEvidence(
                    step=item.step,
                    title=item.title,
                    finding=item.finding,
                    conclusion=item.conclusion,
                )
                for item in advice.evidence
            ],
            aic=[
                AicRow(
                    model=row.model,
                    status=row.status,
                    aic=_finite(row.aic),
                    log_lik=_finite(row.log_lik),
                )
                for row in advice.aic
            ],
            notes=list(advice.notes),
        )

    @application.get(
        "/datasets/{name}/solver-trace",
        response_model=SolverTrace,
        tags=["datasets"],
        summary="经典模型求解过程",
        description=(
            "返回正式拟合的实际轨迹，无抽稀。ISS 先记录多起点剖面搜索，"
            "再记录 MLE 确认。非 OK 拟合没有最终参数。"
        ),
        responses={
            422: {
                "model": ErrorResponse,
                "description": (
                    "code = unknown_dataset / unsupported_model / "
                    "invalid_n_train / event_data_required"
                ),
            }
        },
    )
    def dataset_solver_trace(
        name: str,
        session: SessionDep,
        model: Annotated[str, Query(json_schema_extra={"enum": TRACE_MODELS})],
        n_train: int | None = None,
    ) -> SolverTrace:
        data, _source, _sha = _resolve_dataset(session, name)
        try:
            result = solver_trace(training_data(data, n_train), model)
        except TraceError as exc:
            raise ApiError(422, exc.code, str(exc), field=exc.field) from exc
        return SolverTrace(dataset=name, **result)

    @application.get(
        "/datasets/{name}/gm11-steps",
        response_model=GM11Steps,
        tags=["datasets"],
        summary="GM(1,1) 分步求解",
        description="从指定训练历史的最近 m 个事件时刻计算，下一间隔减最后实测时刻。",
        responses={
            422: {
                "model": ErrorResponse,
                "description": (
                    "code = unknown_dataset / invalid_n_train / event_data_required / "
                    "invalid_window / gm11_fit_failed"
                ),
            }
        },
    )
    def dataset_gm11_steps(
        name: str, session: SessionDep, n_train: int | None = None, m: int = 7
    ) -> GM11Steps:
        data, _source, _sha = _resolve_dataset(session, name)
        try:
            data = training_data(data, n_train)
            steps = gm_window(data, m)
        except TraceError as exc:
            raise ApiError(422, exc.code, str(exc), field=exc.field) from exc
        payload = asdict(steps)
        fit = payload.pop("fit")
        return GM11Steps(
            dataset=name,
            unit=data.unit,
            n_train=data.n,
            m=m,
            **{key: fit[key] for key in ("a", "b", "alpha", "grade")},
            **payload,
        )

    @application.get(
        "/datasets/{name}/profile",
        response_model=Profile,
        tags=["datasets"],
        summary="剖面似然与 GO 曲面",
        description=(
            "Profile likelihood for GO (a and b) or JM (N₀), with the Wald comparison "
            "and, for GO, the two-dimensional log-likelihood surface around the MLE. "
            "A limit that does not exist is null with a note; the search bound is "
            "never returned as an estimate."
        ),
        responses={
            422: {
                "model": ErrorResponse,
                "description": (
                    "未知数据集、模型不是 go/jm，或数据不是事件数据"
                    "（code = unknown_dataset / unsupported_model / not_applicable）"
                ),
            }
        },
    )
    def dataset_profile(
        name: str,
        model: Annotated[
            str,
            Query(
                description="go 给出 a、b 两个剖面与曲面；jm 只给 N₀ 剖面",
                json_schema_extra={"enum": ["go", "jm"]},
            ),
        ],
        session: SessionDep,
    ) -> Profile:
        """Profile likelihood and the GO surface on the full dataset."""
        data, _source, _sha = _resolve_dataset(session, name)
        return _profile_payload(name, data, model)

    @application.get(
        "/datasets/{name}/conclusion",
        response_model=Conclusion,
        tags=["datasets"],
        summary="可靠性结论卡（H4）",
        description=(
            "Build the H4 card on all observations up to the end of the data: "
            "remaining failures, current intensity, mission reliability and the wait "
            "for a target reliability or intensity, each with a delta-method and a "
            "bootstrap interval.\n\n"
            "The card is a release decision and is not used in any evaluation ranking. "
            "The delta interval is omitted (null with a note) when the quantity is not "
            "identifiable; unreachable targets return value = null with the reason."
        ),
        responses={
            422: {
                "model": ErrorResponse,
                "description": (
                    "未知数据集、模型不在能力表内、分组数据、参数越界或拟合状态不是 OK"
                    "（code = unknown_dataset / unsupported_model / not_applicable / "
                    "invalid_parameter / fit_not_ok）"
                ),
            }
        },
    )
    def dataset_conclusion(
        name: str,
        model: Annotated[
            str,
            Query(
                description="只支持 JM、GO、MO、ISS（能力表）",
                json_schema_extra={"enum": ["jm", "go", "mo", "iss"]},
            ),
        ],
        mission: Annotated[
            float, Query(description="任务时长 Δ，与数据同单位，必须为正")
        ],
        session: SessionDep,
        target_reliability: Annotated[
            float | None, Query(description="目标可靠度 R*，须在 (0, 1) 内；默认 0.9")
        ] = 0.9,
        target_intensity: Annotated[
            float | None,
            Query(description="目标失效强度 λ*，必须为正；不给则不计算对应测试时间"),
        ] = None,
        bootstrap: Annotated[
            int,
            Query(
                description=(
                    "bootstrap 次数，1–1000；超过 1000 返回 422"
                    "（code = invalid_parameter）"
                )
            ),
        ] = 200,
        seed: Annotated[int, Query(description="bootstrap 随机种子，记录在响应中")] = 0,
    ) -> Conclusion:
        """H4 conclusion card on all observations up to the end of the data."""
        data, _source, _sha = _resolve_dataset(session, name)
        return _conclusion_payload(
            name,
            data,
            model=model,
            mission=mission,
            target_reliability=target_reliability,
            target_intensity=target_intensity,
            bootstrap=bootstrap,
            seed=seed,
        )

    @application.get(
        "/datasets/{name}/insights",
        response_model=Insights,
        tags=["datasets"],
        summary="数据集解读（规则生成）",
        description=(
            "Trend, data conditions, recommendation and fit anomalies as rule-based "
            "sentences. Computed on the full data and exploratory, like the "
            "recommendation it is derived from."
        ),
        responses={
            422: {
                "model": ErrorResponse,
                "description": "未知数据集或数据无法读取（code = unknown_dataset）",
            }
        },
    )
    def dataset_insights(name: str, session: SessionDep) -> Insights:
        """Rule-based findings for one dataset."""
        data, source, sha = _resolve_dataset(session, name)
        advice = cached_recommendation(name, source, sha, data)
        return Insights(findings=_findings(dataset_findings(summarize(data), advice)))

    @application.get(
        "/datasets/{name}/sensitivity",
        response_model=Sensitivity,
        tags=["datasets"],
        summary="还需测试时间随目标可靠度的变化",
        description=(
            "Required test time over targets from 0.5 to 0.999, from one fit on all "
            "observations, with delta intervals. Unreachable targets have wait = null."
        ),
        responses={
            422: {
                "model": ErrorResponse,
                "description": (
                    "未知数据集、模型不支持、分组数据、参数越界或拟合状态不是 OK"
                    "（code = unknown_dataset / unsupported_model / not_applicable / "
                    "invalid_parameter / fit_not_ok）"
                ),
            }
        },
    )
    def dataset_sensitivity(
        name: str,
        model: Annotated[
            str,
            Query(
                description="只支持 JM、GO、MO、ISS",
                json_schema_extra={"enum": ["jm", "go", "mo", "iss"]},
            ),
        ],
        mission: Annotated[float, Query(description="任务时长 Δ，必须为正")],
        session: SessionDep,
    ) -> Sensitivity:
        """Wait against target reliability for one classical model."""
        data, _source, _sha = _resolve_dataset(session, name)
        if not isinstance(data, EventData):
            raise ApiError(
                422, "not_applicable", "敏感性曲线只支持事件数据", field="name"
            )
        if model.strip().upper() not in CONCLUSION_MODELS:
            raise ApiError(
                422, "unsupported_model", "只支持 JM、GO、MO、ISS", field="model"
            )
        if not math.isfinite(mission) or mission <= 0:
            raise ApiError(
                422, "invalid_parameter", "mission 必须为正", field="mission"
            )
        try:
            curve = sensitivity_curve(data, model, mission=mission)
        except ValueError as exc:
            raise ApiError(422, "fit_not_ok", str(exc), field="model") from exc
        return Sensitivity(
            dataset=name,
            model=curve.model,
            mission=curve.mission,
            unit=curve.unit,
            points=[
                SensitivityPointOut(
                    target=point.target,
                    wait=_finite(point.wait),
                    lower=_finite(point.lower),
                    upper=_finite(point.upper),
                    note=point.note,
                )
                for point in curve.points
            ],
        )

    @application.get(
        "/datasets/{name}/audit",
        response_model=Audit,
        tags=["datasets"],
        summary="泄漏审计（H5）",
        description=(
            "Same members and test segment, three weight sources: A uses test truth "
            "(reproduces the sample project), B a validation tail of the training "
            "segment, C only earlier test errors. Synchronous, possibly tens of "
            "seconds."
        ),
        responses={
            422: {
                "model": ErrorResponse,
                "description": (
                    "未知数据集、分组数据或窗口不合法"
                    "（code = unknown_dataset / not_applicable / invalid_parameter）"
                ),
            }
        },
    )
    def dataset_audit(
        name: str,
        n_train: Annotated[int, Query(description="训练段间隔数")],
        n_test: Annotated[int, Query(description="测试段间隔数")],
        session: SessionDep,
        tail: Annotated[int, Query(description="验证尾段长度；0 表示训练段的 20%")] = 0,
    ) -> Audit:
        """Leakage audit with every registered model as a member."""
        data, _source, _sha = _resolve_dataset(session, name)
        if not isinstance(data, EventData):
            raise ApiError(
                422, "not_applicable", "泄漏审计只支持事件数据", field="name"
            )
        if n_train < 1 or n_test < 1 or n_train + n_test > data.n:
            raise ApiError(
                422,
                "invalid_parameter",
                f"训练段与测试段须为正，且合计不超过 {data.n}",
                field="n_train",
            )
        if tail < 0 or tail >= n_train:
            raise ApiError(
                422,
                "invalid_parameter",
                "验证尾段须短于训练段且不为负",
                field="tail",
            )
        try:
            report = run_audit(name, AuditSpec(n_train, n_test, tail=tail), data=data)
        except ValueError as exc:
            raise ApiError(422, "invalid_parameter", str(exc), field="n_train") from exc
        return _audit_payload(report)

    @application.get(
        "/datasets/{name}/report",
        response_class=HTMLResponse,
        tags=["datasets"],
        summary="下载完整 HTML 报告",
        description=(
            "Run the whole pipeline (``rlab run``) with default windows and return the "
            "single-file report. Built-in event datasets and grouped datasets only; "
            "synchronous, about a minute."
        ),
        responses={
            422: {
                "model": ErrorResponse,
                "description": (
                    "未知数据集，或上传数据集"
                    "（code = unknown_dataset / not_applicable）"
                ),
            }
        },
    )
    def dataset_report(name: str, session: SessionDep) -> Response:
        """Single-file HTML report as a download."""
        _data, source, _sha = _resolve_dataset(session, name)
        if source != "builtin":
            raise ApiError(
                422, "not_applicable", "完整报告目前只支持内置数据集", field="name"
            )
        return Response(
            _render_report(name),
            media_type="text/html; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{name}-report.html"'
            },
        )

    @application.get(
        "/model-catalog", response_model=list[ModelCatalogEntry], tags=["models"]
    )
    def list_model_catalog() -> list[ModelCatalogEntry]:
        return [ModelCatalogEntry.model_validate(asdict(entry)) for entry in CATALOG]

    def get_advice(name: str, job_id: str) -> JobState:
        state = jobs.get(job_id)
        if state is None or state.mode != "model_advice" or state.dataset != name:
            raise ApiError(404, "unknown_job", "没有这个数据集的推荐任务")
        return state

    @application.post(
        "/datasets/{name}/model-advice-jobs",
        response_model=ModelAdviceJob,
        status_code=202,
        tags=["models"],
        responses={422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
    )
    def create_model_advice_job(
        name: str,
        payload: ModelAdviceRequest,
        session: SessionDep,
        settings: Annotated[AssistantSettings, Depends(assistant_settings)],
    ) -> ModelAdviceJob:
        data, _, sha = _resolve_dataset(session, name)
        if payload.web_search and not payload.use_ai:
            raise ApiError(422, "invalid_model_advice", "联网检索需要启用 AI")
        try:
            advice_training_data(data, payload.n_train)
        except ValueError as exc:
            raise ApiError(
                422, "invalid_training_split", str(exc), field="n_train"
            ) from exc

        def work(on_progress, before_save) -> dict:
            result = asyncio.run(
                evaluate_advice_job(
                    settings,
                    data,
                    sha,
                    payload,
                    lambda stage, done, total: on_progress(
                        Progress(stage, 0, 1, done, total)
                    ),
                )
            )
            before_save()
            return result

        try:
            return _advice_job_out(jobs.submit(name, "model_advice", (), work))
        except TooManyJobs as exc:
            raise ApiError(429, "too_many_jobs", "后台任务队列已满") from exc

    @application.get(
        "/datasets/{name}/model-advice-jobs/{job_id}",
        response_model=ModelAdviceJob,
        tags=["models"],
        responses={404: {"model": ErrorResponse}},
    )
    def read_model_advice_job(name: str, job_id: str) -> ModelAdviceJob:
        return _advice_job_out(get_advice(name, job_id))

    @application.delete(
        "/datasets/{name}/model-advice-jobs/{job_id}",
        response_model=ModelAdviceJob,
        tags=["models"],
        responses={404: {"model": ErrorResponse}},
    )
    def cancel_model_advice_job(name: str, job_id: str) -> ModelAdviceJob:
        get_advice(name, job_id)
        state = jobs.cancel(job_id)
        if state is None:
            raise ApiError(404, "unknown_job", "推荐任务已过期")
        return _advice_job_out(state)

    @application.post(
        "/datasets/{name}/model-advice-jobs/{job_id}/select",
        response_model=JobOut,
        status_code=202,
        tags=["models"],
        responses={code: {"model": ErrorResponse} for code in (404, 409, 422, 429)},
    )
    def select_advised_model(
        name: str,
        job_id: str,
        payload: ModelAdviceSelection,
        request: Request,
        session: SessionDep,
    ) -> JobOut:
        state = get_advice(name, job_id)
        advice = state.advice
        if state.status != "done" or advice is None:
            raise ApiError(409, "advice_not_ready", "推荐任务尚未产生可用候选")
        chosen = next(
            (row for row in advice["candidates"] if row["id"] == payload.candidate_id),
            None,
        )
        if not chosen or chosen["rank"] is None or not chosen["expression"]:
            raise ApiError(409, "candidate_not_selectable", "该候选没有通过训练内验证")
        data, _, sha = _resolve_dataset(session, name)
        if sha != advice["dataset_sha256"]:
            raise ApiError(
                409, "advice_dataset_changed", "数据集已更新，请重新寻找候选"
            )
        supplied = payload.experiment
        n_train = advice["assessment"]["n_train"]
        rolling = supplied.rolling
        if (
            supplied.dataset != name
            or (
                supplied.n_train
                if supplied.mode == "holdout"
                else rolling.start
                if rolling
                else None
            )
            != n_train
        ):
            raise ApiError(
                422, "selection_split_mismatch", "实验须沿用推荐任务的训练边界"
            )
        if supplied.mode == "rolling" and (
            supplied.n_train is not None or supplied.n_test is not None
        ):
            raise ApiError(
                422, "invalid_selection_window", "滚动模式只接受 rolling 窗口"
            )
        if supplied.mode == "holdout" and rolling is not None:
            raise ApiError(
                422, "invalid_selection_window", "留出模式不接受 rolling 窗口"
            )
        grouped = isinstance(data, GroupedData)
        n = len(data.counts) if grouped else data.n
        end = (
            n_train + (supplied.n_test or 0)
            if supplied.mode == "holdout"
            else rolling.end
            if rolling and rolling.end is not None
            else n
        )
        if not n_train < end <= n:
            raise ApiError(422, "invalid_selection_window", "选定后的评估窗口越界")
        names = tuple(key.strip().lower() for key in supplied.models)
        _sync_custom(session)
        registry = model_registry()
        if len(set(names)) != len(names) or any(
            key not in registry or (grouped and not _supports_grouped(key, registry))
            for key in names
        ):
            raise ApiError(
                422, "invalid_selection_models", "存在重复或不支持的对比模型"
            )
        key = "adv_" + uuid4().hex[:12]
        provenance = {
            "catalog_key": chosen.get("catalog_key"),
            "ai_model": advice["ai"]["model"] if chosen["source"] == "ai" else None,
            "requirement": advice["requirement"],
            "rationale": chosen.get("rationale"),
            "references": chosen["references"],
            "admission": chosen.get("admission"),
            "created_at": datetime.now(UTC).isoformat(),
        }
        snapshot = _formula_snapshot(chosen["expression"], chosen["source"], provenance)
        extra = {}
        for name_in_run in names:
            row = session.get(CustomModel, name_in_run)
            if row is not None:
                extra[name_in_run] = _formula_snapshot(
                    row.expression, row.source, row.source_detail
                )
        spec = ExperimentSpec(
            dataset=name,
            models=(*names, key),
            mode=supplied.mode,
            n_train=supplied.n_train,
            n_test=supplied.n_test,
            rolling=RollingSpec(n_train, rolling.refit_every, end) if rolling else None,
            tune=supplied.tune,
            seed=supplied.seed,
            holdout_mode=supplied.holdout_mode,
            formula_snapshots={**extra, key: snapshot},
            selection={
                "model_key": key,
                "label": chosen["label"],
                "candidate_id": chosen["id"],
                "evaluation": "选定之后的评估",
                "n_train": n_train,
            },
            evaluation_target="interval_failure_count"
            if grouped
            else "failure_interval",
        )
        engine = _engine(request)

        def work(on_progress, before_save) -> int:
            result = run_experiment(
                spec,
                data=data,
                sha256=sha,
                on_progress=on_progress,
                record_prequential=not grouped and spec.mode == "rolling",
                record_logpdf=not grouped and spec.mode == "rolling",
            )
            before_save()
            with Session(engine) as own:
                own.add(
                    CustomModel(
                        key=key,
                        display_name=chosen["label"],
                        expression=chosen["expression"],
                        scope="experiment",
                        source=chosen["source"],
                        source_detail=provenance,
                        created_at=datetime.now(UTC).replace(tzinfo=None),
                    )
                )
                return _save(own, result)

        try:
            return _job_out(jobs.submit(name, spec.mode, spec.models, work))
        except TooManyJobs as exc:
            raise ApiError(429, "too_many_jobs", "后台任务队列已满") from exc

    @application.post(
        "/custom-models/{key}/promote",
        response_model=StoredAdviceModel,
        tags=["models"],
        responses={code: {"model": ErrorResponse} for code in (404, 409, 422)},
    )
    def promote_advised_model(key: str, session: SessionDep) -> StoredAdviceModel:
        row = session.get(CustomModel, key, with_for_update=True)
        if row is None:
            raise ApiError(404, "unknown_model", "没有这个公式")
        if row.scope != "experiment" or row.retired_at is not None:
            raise ApiError(409, "invalid_model_scope", "仅可将一次性模型加入模型库")
        report = _admission(CustomModelIn(key=row.key, expression=row.expression))
        if not report.admitted:
            raise ApiError(422, "not_admitted", "重新准入未通过")
        row.scope = "library"
        row.source_detail = (row.source_detail or {}) | {
            "promotion_admission": report.model_dump(mode="json")
        }
        session.commit()
        _sync_custom(session)
        return _stored_advice_model(row)

    @application.post(
        "/custom-models/{key}/retire",
        response_model=StoredAdviceModel,
        tags=["models"],
        responses={code: {"model": ErrorResponse} for code in (404, 409)},
    )
    def retire_library_model(key: str, session: SessionDep) -> StoredAdviceModel:
        row = session.get(CustomModel, key, with_for_update=True)
        if row is None:
            raise ApiError(404, "unknown_model", "没有这个公式")
        if row.scope != "library":
            raise ApiError(409, "invalid_model_scope", "只可停用模型库条目")
        if row.retired_at is None:
            row.retired_at = datetime.now(UTC).replace(tzinfo=None)
            session.commit()
        _sync_custom(session)
        return _stored_advice_model(row)

    @application.post(
        "/custom-models/check",
        response_model=AdmissionOut,
        tags=["models"],
        summary="检查自定义公式（不保存）",
        description=(
            "Parse m(t) and run the admission tests. The expression is evaluated by a "
            "whitelisted arithmetic parser; no code is executed."
        ),
        responses={
            422: {
                "model": ErrorResponse,
                "description": (
                    "名称或公式不合法（code = invalid_name / invalid_formula）"
                ),
            }
        },
    )
    def check_custom_model(payload: CustomModelIn) -> AdmissionOut:
        """Admission report without saving anything."""
        return _admission(payload)

    @application.get(
        "/custom-models",
        response_model=list[CustomModelOut],
        tags=["models"],
        summary="已保存的自定义公式",
    )
    def list_custom_models(session: SessionDep) -> list[CustomModelOut]:
        """Stored formulas, by key."""
        rows = session.scalars(
            select(CustomModel)
            .where(CustomModel.scope == "library", CustomModel.retired_at.is_(None))
            .order_by(CustomModel.key)
        ).all()
        return [_custom_model_out(row) for row in rows]

    @application.post(
        "/custom-models",
        response_model=CustomModelOut,
        status_code=201,
        tags=["models"],
        summary="保存通过准入测试的自定义公式",
        responses={
            409: {"model": ErrorResponse, "description": "名称重复（duplicate_name）"},
            422: {
                "model": ErrorResponse,
                "description": (
                    "名称或公式不合法，或未通过准入测试"
                    "（code = invalid_name / invalid_formula / not_admitted）"
                ),
            },
        },
    )
    def save_custom_model(
        payload: CustomModelIn, session: SessionDep
    ) -> CustomModelOut:
        """Admit again on the server, then store; a failed model is never saved."""
        key = payload.key.strip()
        _sync_custom(session)
        if session.get(CustomModel, key) is not None or key in model_registry():
            raise ApiError(409, "duplicate_name", f"名称已存在：{key}", field="key")
        report = _admission(payload)
        if not report.admitted:
            failed = "；".join(
                f"{c.title}：{c.detail}" for c in report.checks if not c.passed
            )
            raise ApiError(
                422, "not_admitted", f"未通过准入测试：{failed}", field="expression"
            )
        description = " ".join(payload.description.split())
        row = CustomModel(
            key=key,
            expression=report.expression,
            display_name=key,
            source_detail={"description": description} if description else None,
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
        session.add(row)
        try:
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            raise ApiError(
                409, "duplicate_name", f"名称已存在：{key}", field="key"
            ) from exc
        _sync_custom(session)
        return _custom_model_out(row)

    @application.delete(
        "/custom-models/{key}",
        status_code=204,
        tags=["models"],
        summary="删除自定义公式（已有实验不受影响）",
        responses={
            404: {"model": ErrorResponse, "description": "未知公式（unknown_model）"}
        },
    )
    def delete_custom_model(key: str, session: SessionDep) -> Response:
        """Remove a formula; stored experiments keep their results."""
        row = session.get(CustomModel, key)
        if row is None or row.scope != "library":
            raise ApiError(404, "unknown_model", f"未知公式：{key}", field="key")
        session.delete(row)
        session.commit()
        _sync_custom(session)
        return Response(status_code=204)

    @application.get(
        "/models",
        response_model=list[ModelInfo],
        tags=["models"],
        summary="模型注册表",
    )
    def models(session: SessionDep) -> list[ModelInfo]:
        """List registered models and their model cards."""
        _sync_custom(session)
        rows = []
        for key, factory in model_registry().items():
            card = factory().describe()
            rows.append(
                ModelInfo(
                    key=key,
                    name=card.name,
                    full_name=card.full_name,
                    family=card.family,
                    assumptions=list(card.assumptions),
                    formulas=card.formulas,
                    params=card.params,
                    supports_grouped=_supports_grouped(key, {key: factory}),
                )
            )
        return rows

    @application.post(
        "/experiments",
        response_model=ExperimentCreated,
        status_code=201,
        tags=["experiments"],
        summary="运行并保存实验",
        responses={
            409: {"description": "实验无法保存：数据集未导入或校验和不一致"},
        },
    )
    def create_experiment(
        payload: ExperimentRequest, session: SessionDep
    ) -> ExperimentCreated:
        """Run the experiment synchronously, persist it and return its summary."""
        spec = _experiment_spec(payload, session)
        data, source, sha256 = _resolve_dataset(session, payload.dataset)
        try:
            result = _run(spec, source, data, sha256)
        except ValueError as exc:
            raise HTTPException(422, f"实验参数不合法：{exc}") from exc
        try:
            experiment_id = _save(session, result)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        detail = load_experiment(session, experiment_id)
        return ExperimentCreated(
            **_summary(experiment_id, detail), n_models=len(detail["runs"])
        )

    def simulation_job_out(state: JobState) -> SimulationJob:
        return SimulationJob(
            id=state.id,
            status=state.status,
            done=state.done,
            total=state.total,
            created_at=state.created_at,
            started_at=state.started_at,
            finished_at=state.finished_at,
            cancel_requested=state.cancel_requested,
            error=state.error,
            result=asdict(state.simulation_report) if state.simulation_report else None,
        )

    @application.post(
        "/simulation-jobs",
        status_code=202,
        response_model=SimulationJob,
        tags=["simulation"],
        summary="提交后台 NHPP 模拟实验",
        description=(
            "与实验共用单工作线程及队列上限。模拟只在本进程保留，"
            "不出现在 GET /experiment-jobs。每次期望事件最多 10,000，"
            "总期望事件最多 1,000,000。"
        ),
        responses={
            422: {
                "model": ErrorResponse,
                "description": (
                    "code = invalid_simulation_request / missing_simulation_params / "
                    "extra_simulation_params / invalid_simulation_params / "
                    "simulation_too_large"
                ),
            },
            429: {
                "model": ErrorResponse,
                "description": "排队已满（code = too_many_jobs）",
            },
        },
    )
    def create_simulation_job(payload: SimulationRequest) -> SimulationJob:
        required = set(SIMULATION_PARAMETERS[payload.model])
        missing, extra = (
            required - payload.params.keys(),
            payload.params.keys() - required,
        )
        if missing:
            raise ApiError(
                422,
                "missing_simulation_params",
                "缺少参数：" + ", ".join(sorted(missing)),
                field="params",
            )
        if extra:
            raise ApiError(
                422,
                "extra_simulation_params",
                "多余参数：" + ", ".join(sorted(extra)),
                field="params",
            )
        try:
            expected = expected_event_count(
                payload.model, payload.params, payload.horizon
            )
        except ValueError as exc:
            raise ApiError(
                422, "invalid_simulation_params", str(exc), field="params"
            ) from exc
        if expected > 10_000 or expected * payload.reps > 1_000_000:
            raise ApiError(422, "simulation_too_large", "预计事件量超出模拟上限")

        def work(on_progress, _before_save):
            def on_step(done: int, total: int) -> None:
                on_progress(Progress(payload.model, 0, 1, done, total))

            return simulate(
                payload.model,
                payload.params,
                payload.horizon,
                payload.reps,
                payload.seed,
                on_step=on_step,
            )

        try:
            state = jobs.submit(
                "模拟数据",
                "simulation",
                (payload.model,),
                work,
                total=payload.reps,
            )
        except TooManyJobs as exc:
            raise ApiError(429, "too_many_jobs", "后台队列已满，请等任务完成") from exc
        return simulation_job_out(state)

    @application.get(
        "/simulation-jobs/{job_id}",
        response_model=SimulationJob,
        tags=["simulation"],
        summary="查询模拟实验进度和结果",
        responses={
            404: {
                "model": ErrorResponse,
                "description": "未知任务（code = unknown_job）",
            }
        },
    )
    def simulation_job_detail(job_id: str) -> SimulationJob:
        state = jobs.get(job_id, simulation=True)
        if state is None:
            raise ApiError(404, "unknown_job", "未找到模拟任务")
        return simulation_job_out(state)

    @application.delete(
        "/simulation-jobs/{job_id}",
        response_model=SimulationJob,
        tags=["simulation"],
        summary="取消模拟实验",
        responses={
            404: {
                "model": ErrorResponse,
                "description": "未知任务（code = unknown_job）",
            }
        },
    )
    def cancel_simulation_job(job_id: str) -> SimulationJob:
        state = jobs.cancel(job_id, simulation=True)
        if state is None:
            raise ApiError(404, "unknown_job", "未找到模拟任务")
        return simulation_job_out(state)

    @application.post(
        "/experiment-jobs",
        response_model=JobOut,
        status_code=202,
        tags=["experiments"],
        summary="在后台运行实验",
        responses={
            429: {
                "model": ErrorResponse,
                "description": "排队已满（code = too_many_jobs）",
            },
        },
    )
    def create_job(
        payload: ExperimentRequest, request: Request, session: SessionDep
    ) -> JobOut:
        """Validate now, run later; poll the job for progress and the experiment id."""
        spec = _experiment_spec(payload, session)
        data, source, sha256 = _resolve_dataset(session, payload.dataset)
        engine = _engine(request)

        def work(on_progress, before_save) -> int:
            try:
                result = _run(spec, source, data, sha256, on_progress)
            except ValueError as exc:
                raise JobFailed(f"实验参数不合法：{exc}") from exc
            before_save()
            with Session(engine) as own:
                try:
                    return _save(own, result)
                except ValueError as exc:
                    raise JobFailed(str(exc)) from exc

        try:
            state = jobs.submit(spec.dataset, spec.mode, spec.models, work)
        except TooManyJobs as exc:
            raise ApiError(
                429, "too_many_jobs", "排队的实验太多，请等一些完成后再提交"
            ) from exc
        return _job_out(state)

    @application.get(
        "/experiment-jobs",
        response_model=list[JobOut],
        tags=["experiments"],
        summary="后台实验列表",
    )
    def list_jobs() -> list[JobOut]:
        """Jobs of this server process, newest first."""
        return [_job_out(state) for state in jobs.all()]

    @application.get(
        "/experiment-jobs/{job_id}",
        response_model=JobOut,
        tags=["experiments"],
        summary="后台实验进度",
        responses={
            404: {
                "model": ErrorResponse,
                "description": "没有这个任务（code = unknown_job）",
            },
        },
    )
    def job_detail(job_id: str) -> JobOut:
        """Progress counts forecast steps, which do not all take equally long."""
        state = jobs.get(job_id)
        if state is None or state.mode == "model_advice":
            raise ApiError(404, "unknown_job", "没有这个任务，可能服务已重启")
        return _job_out(state)

    @application.delete(
        "/experiment-jobs/{job_id}",
        response_model=JobOut,
        tags=["experiments"],
        summary="取消后台实验",
        responses={
            404: {
                "model": ErrorResponse,
                "description": "没有这个任务（code = unknown_job）",
            },
        },
    )
    def cancel_job(job_id: str) -> JobOut:
        """Stop at the next step; a cancelled experiment stores nothing."""
        existing = jobs.get(job_id)
        if existing is None or existing.mode == "model_advice":
            raise ApiError(404, "unknown_job", "没有这个任务，可能服务已重启")
        state = jobs.cancel(job_id)
        if state is None:
            raise ApiError(404, "unknown_job", "没有这个任务，可能服务已重启")
        return _job_out(state)

    @application.get(
        "/experiments",
        response_model=list[ExperimentSummary],
        tags=["experiments"],
        summary="最近的实验",
    )
    def list_experiments(
        session: SessionDep, limit: LimitParam = 20
    ) -> list[ExperimentSummary]:
        """List recent experiments, newest first."""
        rows = session.execute(
            select(Experiment, Dataset)
            .join(Dataset, Experiment.dataset_id == Dataset.id)
            .order_by(Experiment.finished_at.desc(), Experiment.id.desc())
            .limit(limit)
        ).all()
        return [
            ExperimentSummary(
                id=experiment.id,
                dataset=dataset.name,
                mode=experiment.mode,
                status=experiment.status,
                seed=experiment.seed,
                git_commit=experiment.git_commit,
                started_at=experiment.started_at.replace(tzinfo=UTC),
                finished_at=experiment.finished_at.replace(tzinfo=UTC),
            )
            for experiment, dataset in rows
        ]

    @application.get(
        "/experiments/{experiment_id}",
        response_model=ExperimentDetail,
        tags=["experiments"],
        summary="实验详情",
        responses={404: {"description": "未知实验"}},
    )
    def experiment_detail(experiment_id: int, session: SessionDep) -> ExperimentDetail:
        """Return status, parameters and metrics for every model in the experiment."""
        try:
            detail = load_experiment(session, experiment_id)
        except LookupError as exc:
            raise HTTPException(404, f"未知实验：{experiment_id}") from exc
        return _experiment_detail_payload(experiment_id, detail)

    @application.get(
        "/experiments/{experiment_id}/bundle",
        response_class=Response,
        tags=["experiments"],
        summary="下载实验可复现包",
        description="读取已存实验并下载 experiment-{id}-bundle.zip，导出时不重新拟合。",
        responses={
            200: {
                "content": {
                    "application/zip": {
                        "schema": {"type": "string", "format": "binary"}
                    }
                },
                "headers": {
                    "Content-Disposition": {
                        "schema": {"type": "string"},
                        "description": "experiment-{id}-bundle.zip",
                    }
                },
            },
            404: {
                "model": ErrorResponse,
                "description": "未知实验（code = unknown_experiment）",
            },
            409: {
                "model": ErrorResponse,
                "description": ("code = bundle_dataset_changed / bundle_unsupported"),
            },
        },
    )
    def experiment_bundle(experiment_id: int, session: SessionDep) -> Response:
        try:
            archive = export_saved_bundle(session, experiment_id)
        except BundleExportError as exc:
            status = 404 if exc.code == "unknown_experiment" else 409
            raise ApiError(status, exc.code, str(exc)) from exc
        filename = f"experiment-{experiment_id}-bundle.zip"
        return Response(
            archive,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @application.get(
        "/experiments/{experiment_id}/predictions",
        response_model=list[PredictionOut],
        tags=["experiments"],
        summary="逐点预测",
        responses={404: {"description": "未知实验"}, 422: {"description": "未知模型"}},
    )
    def experiment_predictions(
        experiment_id: int, session: SessionDep, model: ModelFilter = None
    ) -> list[PredictionOut]:
        """Return persisted point forecasts ordered by failure index."""
        experiment = session.get(Experiment, experiment_id)
        if experiment is None:
            raise HTTPException(404, f"未知实验：{experiment_id}")
        runs = {run.model: run for run in experiment.runs}
        if model is None:
            chosen = sorted(runs.values(), key=lambda run: run.model)
        else:
            key = model.strip().upper()
            if key not in runs:
                raise HTTPException(422, f"实验 {experiment_id} 中没有模型 {model}")
            chosen = [runs[key]]
        rows = []
        for run in chosen:
            for point in sorted(run.predictions, key=lambda item: item.idx):
                rows.append(
                    PredictionOut(
                        model=run.model,
                        index=point.idx,
                        actual=float(point.actual),
                        point=_finite(point.point),
                        median=_finite(point.median),
                        mean=_finite(point.mean),
                        status=point.status,
                        basis=point.basis,
                        reason=point.reason,
                        refitted=point.refitted,
                        fit_status=point.fit_status,
                    )
                )
        return rows

    @application.get(
        "/experiments/{experiment_id}/comparison",
        response_model=Comparison,
        tags=["experiments"],
        summary="对比页数据",
        description=(
            "Ranking and metrics under three scopes (all / common / comparable), the "
            "cumulative absolute error curve on the shared points, models excluded for "
            "low coverage and the residual tests. Every number is computed here; the "
            "front end only renders it.\n\n"
            "``cumulative_abs_error`` is aligned one-to-one with ``indices``; holdout "
            "experiments have no rolling curve, so the list is empty."
        ),
        responses={
            404: {
                "model": ErrorResponse,
                "description": "未知实验（code = unknown_experiment）",
            }
        },
    )
    def experiment_comparison(
        experiment_id: int,
        session: SessionDep,
        ensembles: Annotated[
            bool,
            Query(
                description=(
                    "滚动实验是否加入四种组合模型（由已存预测现算，不落库）；"
                    "加入后共同点与名次重新计算"
                )
            ),
        ] = False,
    ) -> Comparison:
        """Ranking, cumulative errors, coverage and residual tests."""
        detail = _load_detail(session, experiment_id)
        if ensembles and detail["mode"] == "rolling" and len(detail["runs"]) > 1:
            detail = _with_ensembles(detail)
        return _comparison_payload(experiment_id, detail)

    @application.get(
        "/experiments/{experiment_id}/prequential",
        response_model=Prequential,
        tags=["experiments"],
        summary="预测质量诊断（H3）",
        description=(
            "u-plot, y-plot and the sequential likelihood ratio for a rolling "
            "experiment. Holdout experiments have no prequential predictions and "
            "return 422 ``not_rolling``; experiments created before the ``u`` / "
            "``logpdf`` columns existed return 409 ``prequential_unavailable``. Both "
            "tell the user to rerun the experiment."
        ),
        responses={
            404: {
                "model": ErrorResponse,
                "description": "未知实验（code = unknown_experiment）",
            },
            409: {
                "model": ErrorResponse,
                "description": (
                    "迁移前的实验没有 u / logpdf 数据，需重新运行"
                    "（code = prequential_unavailable）"
                ),
            },
            422: {
                "model": ErrorResponse,
                "description": (
                    "holdout 实验没有诊断数据，或 reference 不在模型列表中"
                    "（code = not_rolling / invalid_parameter）"
                ),
            },
        },
    )
    def experiment_prequential(
        experiment_id: int,
        session: SessionDep,
        reference: Annotated[
            str | None,
            Query(
                description=(
                    "参考模型；省略时取该实验第一个有预测分布的模型，"
                    "Plr.reference 回显实际值"
                )
            ),
        ] = None,
    ) -> Prequential:
        """u-plot, y-plot and PLR for a rolling experiment."""
        detail = _load_detail(session, experiment_id)
        if detail["mode"] != "rolling":
            raise ApiError(
                422,
                "not_rolling",
                "holdout 实验没有逐步预测，无法做预测质量诊断",
                field="experiment_id",
            )
        if not detail["prequential_available"]:
            raise ApiError(
                409,
                "prequential_unavailable",
                "该实验创建于迁移之前，没有 u / logpdf 数据；请重新运行实验",
                field="experiment_id",
            )
        return _evaluate_prequential(experiment_id, detail, reference)

    @application.get(
        "/assistant/status",
        response_model=AssistantStatus,
        tags=["assistant"],
        summary="解释助手配置状态",
    )
    def assistant_status(
        settings: Annotated[AssistantSettings, Depends(assistant_settings)],
    ) -> AssistantStatus:
        return AssistantStatus(
            configured=settings.enabled, model=settings.deepseek_model
        )

    @application.post(
        "/experiments/{experiment_id}/assistant",
        response_model=AssistantResponse,
        tags=["assistant"],
        summary="解释实验结果",
        description=(
            "按用户请求发送实验图表数据、指标、排名与诊断。"
            "只有显式授权才发送逐点观测。可以显式设置结论卡的任务时长。"
        ),
        responses={
            404: {
                "model": ErrorResponse,
                "description": "未知实验（code = unknown_experiment）",
            },
            422: {
                "model": ErrorResponse,
                "description": "无效问题（invalid_assistant_question）",
            },
            502: {
                "model": ErrorResponse,
                "description": "助手上游服务错误或返回空回答",
            },
            503: {
                "model": ErrorResponse,
                "description": "未配置（code = assistant_disabled）",
            },
            504: {
                "model": ErrorResponse,
                "description": "超时（code = assistant_timeout）",
            },
        },
    )
    async def experiment_assistant(
        experiment_id: int,
        payload: AssistantRequest,
        session: SessionDep,
        settings: Annotated[AssistantSettings, Depends(assistant_settings)],
    ) -> AssistantResponse:
        if not payload.question.strip():
            raise ApiError(
                422, "invalid_assistant_question", "问题不能为空", field="question"
            )
        if not settings.enabled:
            raise ApiError(503, "assistant_disabled", "未配置 DeepSeek 密钥")
        context, truncated = await run_in_threadpool(
            _assistant_context, experiment_id, session, payload
        )
        try:
            reply = await ask_deepseek(
                settings,
                payload.question,
                context,
                truncated,
                history=[turn.model_dump() for turn in payload.history],
            )
        except AssistantError as exc:
            messages = {
                "assistant_disabled": "未配置 DeepSeek 密钥",
                "assistant_timeout": "DeepSeek 请求超时",
                "assistant_upstream": "DeepSeek 服务返回错误",
                "assistant_empty_answer": "DeepSeek 返回空回答",
            }
            status_detail = (
                str(exc.upstream_status) if exc.upstream_status is not None else None
            )
            raise ApiError(
                exc.status, exc.code, messages[exc.code], detail=status_detail
            ) from None
        return AssistantResponse.model_validate(asdict(reply))

    @application.post(
        "/experiments/{experiment_id}/check-text",
        response_model=NumberCheck,
        tags=["experiments"],
        summary="核对文本中的实验数字",
        description=(
            "使用 GET /experiments/{experiment_id} 返回的完整结构化详情。"
            "结论卡按数据集和任务时长另算。文字解读不作为数值来源。"
            "一至两位有效数字的弱匹配不算证实。"
        ),
        responses={
            404: {
                "model": ErrorResponse,
                "description": "未知实验（code = unknown_experiment）",
            },
            422: {
                "model": ErrorResponse,
                "description": (
                    "文本超长（code = text_too_long）或请求格式无效"
                    "（code = invalid_check_text）"
                ),
            },
        },
    )
    def experiment_check_text(
        experiment_id: int, payload: NumberCheckRequest, session: SessionDep
    ) -> NumberCheck:
        """Check the submitted text against the JSON exposed by experiment detail."""
        detail = _load_detail(session, experiment_id)
        results = _experiment_detail_payload(experiment_id, detail).model_dump(
            mode="json"
        )
        return NumberCheck.model_validate(asdict(check_numbers(payload.text, results)))

    @application.get(
        "/experiments/{experiment_id}/insights",
        response_model=Insights,
        tags=["experiments"],
        summary="实验解读（规则生成）",
        description=(
            "Accuracy, coverage, residual and calibration readings of a stored "
            "experiment as rule-based sentences. Nothing is refitted."
        ),
        responses={
            404: {
                "model": ErrorResponse,
                "description": "未知实验（code = unknown_experiment）",
            }
        },
    )
    def experiment_insights(experiment_id: int, session: SessionDep) -> Insights:
        """Rule-based findings for one experiment."""
        detail = _load_detail(session, experiment_id)
        return Insights(findings=_findings(_experiment_findings(experiment_id, detail)))

    return application


load_plugins_from_env()
app = create_app()
