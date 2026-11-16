"""FastAPI application exposing data, models and persisted experiments.

The API runs experiments synchronously: the course workloads finish quickly and
the worker thread keeps the event loop free. Persistence is delegated to the
repository so the same result object feeds the CLI, the database and HTTP.
"""

from __future__ import annotations

import hashlib
import math
import re
import tempfile
from collections.abc import Iterator
from datetime import UTC
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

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
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from reliabilitylab.data.contracts import (
    DataKind,
    EventData,
    GroupedData,
    from_failure_times,
    from_grouped,
    from_intervals,
)
from reliabilitylab.data.eda import summarize
from reliabilitylab.data.io import load_table
from reliabilitylab.data.registry import dataset_sha256, list_datasets, load_dataset
from reliabilitylab.experiment import ExperimentSpec, model_registry, run_experiment
from reliabilitylab.validation.recommend import recommend
from reliabilitylab.validation.rolling import RollingSpec
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from reliabilitylab_api.config import Settings
from reliabilitylab_api.models import Dataset, Experiment
from reliabilitylab_api.repository import (
    dataset_names,
    load_experiment,
    load_stored_dataset,
    save_experiment,
    store_uploaded_dataset,
)
from reliabilitylab_api.schemas import (
    AicRow,
    Curve,
    DatasetDetail,
    DatasetSummary,
    ErrorResponse,
    EventObservation,
    ExperimentCreated,
    ExperimentDetail,
    ExperimentRequest,
    ExperimentSummary,
    GroupObservation,
    HealthResponse,
    LaplacePoint,
    MeanTest,
    MetricValue,
    ModelInfo,
    Observations,
    PredictionOut,
    Recommendation,
    RecommendationEvidence,
    RecommendedModel,
    RejectedModel,
    RunDetail,
    TrendInfo,
)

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
        name=report.name,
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


def _finite_map(values: dict[str, Any] | None) -> dict[str, float | None] | None:
    """Sanitize a parameter or standard-error mapping."""
    if values is None:
        return None
    return {str(key): _finite(value) for key, value in values.items()}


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


def _experiment_spec(payload: ExperimentRequest, session: Session) -> ExperimentSpec:
    """Validate a request against the registry and build a core specification."""
    if payload.dataset not in set(dataset_names(session)):
        raise HTTPException(422, f"未知数据集：{payload.dataset}")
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
    if not isinstance(data, EventData):
        raise HTTPException(
            422, f"数据集 {payload.dataset} 为分组数据，实验仅支持事件数据"
        )
    n = data.n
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
            start=payload.rolling.start if payload.rolling else None,
            refit_every=payload.rolling.refit_every if payload.rolling else 1,
            end=payload.rolling.end if payload.rolling else None,
        )
        start = (
            rolling.start if rolling.start is not None else max(math.ceil(n / 2), 20)
        )
        end = rolling.end if rolling.end is not None else n
        if not 1 <= start < end <= n:
            raise HTTPException(422, f"窗口越界：需满足 1 ≤ start < end ≤ {n}")
    return ExperimentSpec(
        dataset=payload.dataset,
        models=tuple(names),
        mode=payload.mode,
        n_train=payload.n_train,
        n_test=payload.n_test,
        rolling=rolling,
        tune=payload.tune,
        seed=payload.seed,
        holdout_mode=payload.holdout_mode,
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


def create_app(engine: Engine | None = None) -> FastAPI:
    """Build the application; tests inject an in-memory engine."""
    application = FastAPI(
        title="ReliabilityLab API",
        version="0.2.0",
        description=(
            "软件可靠性分析平台的 REST 接口：数据集（含上传）、趋势与模型推荐、"
            "模型注册表、实验运行与持久化结果。"
            "NaN 和 inf 一律序列化为 null，并保留 status。"
        ),
    )
    application.state.engine = engine

    @application.exception_handler(ApiError)
    def _api_error(_request: Request, exc: ApiError) -> JSONResponse:
        """Serialize failures with the fixed envelope new endpoints promise."""
        return JSONResponse(status_code=exc.status_code, content=exc.payload())

    application.add_middleware(
        CORSMiddleware,
        allow_origins=FRONTEND_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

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
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ApiError(
                422,
                "invalid_encoding",
                "文件不是 UTF-8 编码",
                field="file",
                detail=str(exc),
            ) from exc
        with tempfile.NamedTemporaryFile(
            "w", suffix=".csv", delete=False, encoding="utf-8", newline=""
        ) as handle:
            handle.write(text)
            temp_path = Path(handle.name)
        try:
            table = load_table(temp_path, DataKind(data_kind), header=None)
        except ValueError as exc:
            raise _upload_failure(exc) from exc
        finally:
            temp_path.unlink(missing_ok=True)
        values = table.values
        if len(values) > MAX_UPLOAD_ROWS:
            raise ApiError(
                413,
                "too_many_rows",
                f"行数超过 {MAX_UPLOAD_ROWS}",
                field="file",
                detail=f"{len(values)} rows",
            )
        try:
            if data_kind == DataKind.INTERFAILURE_TIMES:
                data = from_intervals(values, unit=unit)
            elif data_kind == DataKind.FAILURE_TIMES:
                data = from_failure_times(values, end_time, unit=unit)
            else:
                if any(not float(value).is_integer() for value in values):
                    raise ApiError(
                        422, "invalid_number", "grouped_counts 必须为整数", field="file"
                    )
                edges = [float(index) for index in range(len(values) + 1)]
                data = from_grouped(edges, values.astype(int), unit=unit)
        except ValueError as exc:
            raise _upload_failure(exc) from exc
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
        data, _source, _sha = _resolve_dataset(session, name)
        advice = recommend(data, scope="full_data")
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
        "/models",
        response_model=list[ModelInfo],
        tags=["models"],
        summary="模型注册表",
    )
    def models() -> list[ModelInfo]:
        """List registered models and their model cards."""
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
            result = (
                run_experiment(spec)
                if source == "builtin"
                else run_experiment(spec, data=data, sha256=sha256)
            )
        except ValueError as exc:
            raise HTTPException(422, f"实验参数不合法：{exc}") from exc
        try:
            experiment_id = save_experiment(session, result)
            session.commit()
        except ValueError as exc:
            session.rollback()
            message = str(exc)
            if "dataset not imported" in message:
                message = (
                    f"数据集尚未导入，请先运行 import_datasets（{payload.dataset}）"
                )
            raise HTTPException(409, f"实验无法保存：{message}") from exc
        detail = load_experiment(session, experiment_id)
        return ExperimentCreated(
            **_summary(experiment_id, detail), n_models=len(detail["runs"])
        )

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
        return ExperimentDetail(
            **_summary(experiment_id, detail),
            dataset_sha256=detail["dataset_sha256"],
            spec=detail["spec"],
            common=detail["common"],
            runs=[_run_detail(name, run) for name, run in detail["runs"].items()],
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

    return application


app = create_app()
