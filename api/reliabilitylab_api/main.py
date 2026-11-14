"""FastAPI application exposing data, models and persisted experiments.

The API runs experiments synchronously: the course workloads finish quickly and
the worker thread keeps the event loop free. Persistence is delegated to the
repository so the same result object feeds the CLI, the database and HTTP.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from datetime import UTC
from functools import lru_cache
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from reliabilitylab.data.contracts import EventData
from reliabilitylab.data.eda import summarize
from reliabilitylab.data.registry import dataset_sha256, list_datasets, load_dataset
from reliabilitylab.experiment import ExperimentSpec, model_registry, run_experiment
from reliabilitylab.validation.rolling import RollingSpec
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from reliabilitylab_api.config import Settings
from reliabilitylab_api.models import Dataset, Experiment
from reliabilitylab_api.repository import load_experiment, save_experiment
from reliabilitylab_api.schemas import (
    DatasetDetail,
    DatasetSummary,
    ExperimentCreated,
    ExperimentDetail,
    ExperimentRequest,
    ExperimentSummary,
    HealthResponse,
    LaplacePoint,
    MetricValue,
    ModelInfo,
    PredictionOut,
    RunDetail,
    TrendInfo,
)

FRONTEND_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]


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


def _experiment_spec(payload: ExperimentRequest) -> ExperimentSpec:
    """Validate a request against the registry and build a core specification."""
    if payload.dataset not in list_datasets():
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
        data = load_dataset(payload.dataset)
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
    )


def create_app(engine: Engine | None = None) -> FastAPI:
    """Build the application; tests inject an in-memory engine."""
    application = FastAPI(
        title="ReliabilityLab API",
        version="0.1.0",
        description=(
            "软件可靠性分析平台的 REST 接口：数据集与趋势摘要、模型注册表、"
            "实验运行与持久化结果。NaN 和 inf 一律序列化为 null，并保留 status。"
        ),
    )
    application.state.engine = engine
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
    def datasets() -> list[DatasetSummary]:
        """List registry datasets with sample size, unit and trend category."""
        rows = []
        for name in list_datasets():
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
                )
            )
        return rows

    @application.get(
        "/datasets/{name}",
        response_model=DatasetDetail,
        tags=["datasets"],
        summary="数据集详情与趋势判定",
        responses={422: {"description": "未知数据集或数据无法读取"}},
    )
    def dataset_detail(name: str) -> DatasetDetail:
        """Return metadata, EDA summary, rolling Laplace statistics and reasons."""
        try:
            data = load_dataset(name)
        except ValueError as exc:
            if str(exc).startswith("Unknown dataset"):
                raise HTTPException(422, f"未知数据集：{name}") from exc
            raise HTTPException(422, f"数据集读取失败：{exc}") from exc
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
            running_mean=None
            if running is None
            else [_finite(value) for value in running],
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
        spec = _experiment_spec(payload)
        try:
            result = run_experiment(spec)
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
