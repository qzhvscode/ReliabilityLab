"""Transactional import and persistence of auditable experiment results.

Functions flush but never commit: callers own transaction boundaries and rollback.
"""

import math
from dataclasses import asdict
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from reliabilitylab.data.contracts import (
    DataKind,
    DatasetMeta,
    EventData,
    GroupedData,
    from_grouped,
    from_intervals,
)
from reliabilitylab.data.registry import DEFAULT_ROOT, list_datasets, load_dataset
from reliabilitylab.experiment import ExperimentResult
from reliabilitylab.models.base import FitStatus, PredStatus
from reliabilitylab.validation.rolling import RollingResult
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from reliabilitylab_api.models import (
    Annotation,
    Dataset,
    Experiment,
    Metric,
    ModelRun,
    Observation,
    Prediction,
)


def _clean(value: Any) -> Any:
    """Convert dataclass payload values to strict JSON, mapping nonfinite numbers to null."""
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, np.generic):
        return _clean(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    return value


def _number(value: float | None) -> float | None:
    return float(value) if value is not None and math.isfinite(value) else None


def _utc_naive(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


def import_datasets(session: Session, root: str | Path | None = None) -> int:
    """Import registry datasets idempotently, updating records when SHA-256 changes.

    Observations are replaced only when CSV bytes change; metadata-only changes
    are refreshed without replacing observations. Callers own the transaction.
    """
    base = Path(root) if root is not None else DEFAULT_ROOT
    for name in list_datasets(base):
        data = load_dataset(name, base)  # also validates SHA and metadata
        info = yaml.safe_load(
            (base / name / "metadata.yaml").read_text(encoding="utf-8")
        )
        dataset = session.scalar(select(Dataset).where(Dataset.name == name))
        metadata = {
            "data_kind": info["data_kind"],
            "unit": info["unit"],
            "n_failures": info["n_failures"],
            "censor_time": info.get("censor_time"),
            "source": info["source_url"],
            "license": info["license"],
            "sha256": info["sha256"],
            "notes": info.get("notes", ""),
        }
        same_data = dataset is not None and dataset.sha256 == info["sha256"]
        if dataset is not None and all(
            getattr(dataset, k) == v for k, v in metadata.items()
        ):
            continue
        if dataset is None:
            dataset = Dataset(name=name)
            session.add(dataset)
        elif not same_data:
            session.execute(
                delete(Observation).where(Observation.dataset_id == dataset.id)
            )
        for key, value in metadata.items():
            setattr(dataset, key, value)
        dataset.imported_at = datetime.now(UTC).replace(tzinfo=None)
        session.flush()
        if same_data:
            continue
        if isinstance(data, EventData):
            for i, (end, interval) in enumerate(
                zip(data.times, data.intervals, strict=True), 1
            ):
                session.add(
                    Observation(
                        dataset_id=dataset.id,
                        idx=i,
                        t_start=float(end - interval),
                        t_end=float(end),
                        value=float(interval),
                        count=None,
                    )
                )
        else:
            for i, count in enumerate(data.counts, 1):
                session.add(
                    Observation(
                        dataset_id=dataset.id,
                        idx=i,
                        t_start=float(data.edges[i - 1]),
                        t_end=float(data.edges[i]),
                        value=None,
                        count=int(count),
                    )
                )
    session.flush()
    return len(list_datasets(base))


def _metric_rows(run: ModelRun, scope: str, metric: Any) -> None:
    for name in ("mae", "ae", "mspe", "rmse", "r2"):
        run.metrics.append(
            Metric(
                scope=scope,
                name=name,
                value=_number(getattr(metric, name)),
                n_used=metric.n_used,
                n_total=metric.n_total,
                n_missing_pred=metric.n_missing_pred,
                n_ae_undefined=metric.n_ae_undefined,
            )
        )


def _failed_status(status: Any) -> bool:
    """Whether an explicit fit or forecast status denotes a program failure."""
    return getattr(status, "value", status) == FitStatus.FAILED.value


def _experiment_status(result: ExperimentResult) -> str:
    """Classify an experiment as ok, ok_with_missing or partial_failure.

    Model-declared outcomes such as NO_FINITE_MEDIAN and EXHAUSTED are legitimate
    conclusions, not failures. Only an explicit FAILED fit or forecast makes the
    experiment a partial failure; a missing finite point otherwise only removes
    points from scoring.
    """
    has_failure = False
    has_gap = False
    for run in result.results.values():
        if run.fit is not None and _failed_status(run.fit.status):
            has_failure = True
        for point in run.points:
            forecast = point.forecast
            if _failed_status(forecast.status):
                has_failure = True
            if _failed_status(getattr(point, "fit_status", None)):
                has_failure = True
            snapshot = getattr(point, "fit", None)
            if snapshot is not None and _failed_status(snapshot.status):
                has_failure = True
            if (
                getattr(forecast.status, "value", forecast.status)
                != PredStatus.OK.value
                or forecast.point is None
                or not math.isfinite(forecast.point)
            ):
                has_gap = True
    if has_failure:
        return "partial_failure"
    return "ok_with_missing" if has_gap else "ok"


def save_experiment(session: Session, result: ExperimentResult) -> int:
    """Persist one ExperimentResult; dataset must already be imported; return ID.

    The checksum recorded by ``run_experiment`` must match the imported dataset
    row. A mismatch (registry CSV updated without re-importing) raises
    ValueError before any row is written instead of storing either value.
    """
    dataset = session.scalar(select(Dataset).where(Dataset.name == result.spec.dataset))
    if dataset is None:
        raise ValueError(f"dataset not imported: {result.spec.dataset}")
    if not result.dataset_sha256:
        raise ValueError("experiment is missing dataset_sha256; use run_experiment")
    if result.dataset_sha256 != dataset.sha256:
        raise ValueError(
            "数据集已更新，请先运行 import_datasets 重新导入："
            f"{result.spec.dataset} 实验使用 {result.dataset_sha256}，"
            f"数据库为 {dataset.sha256}"
        )
    common = result.common
    common_meta = (
        None
        if common is None
        else _clean(
            {
                "indices": common.indices,
                "ranks": common.ranks,
                "warning": common.warning,
                "eligible": common.eligible,
                "excluded": common.excluded,
                "comparable_indices": common.comparable_indices,
                "comparable_ranks": common.comparable_ranks,
            }
        )
    )
    exp = Experiment(
        dataset_id=dataset.id,
        mode=result.spec.mode,
        dataset_sha256=result.dataset_sha256,
        spec_json=_clean(asdict(result.spec)),
        common_json=common_meta,
        seed=result.spec.seed,
        git_commit=result.git_commit,
        started_at=_utc_naive(result.started_at),
        finished_at=_utc_naive(result.finished_at),
        status=_experiment_status(result),
        prequential_available=result.prequential_recorded,
    )
    session.add(exp)
    for name, model in result.results.items():
        fit = model.fit
        if fit is None:
            raise ValueError(f"missing fit result: {name}")
        nonfinite = {
            key: repr(float(getattr(fit, key)))
            for key in ("log_lik", "aic", "elapsed_s")
            if not math.isfinite(getattr(fit, key))
        }
        run = ModelRun(
            model=name,
            status=fit.status.value,
            params_json=_clean(fit.params),
            std_err_json=_clean(fit.std_err),
            log_lik=_number(fit.log_lik),
            aic=_number(fit.aic),
            nonfinite_json=nonfinite,
            warnings_json=list(fit.warnings),
            elapsed_s=_number(fit.elapsed_s),
            solver=fit.solver,
            n_obs=fit.n_obs,
            tuning_json=_clean(result.tuning.get(name, {})),
            curve_json=_clean(result.curves.get(name)),
        )
        exp.runs.append(run)
        for p in model.points:
            f = p.forecast
            invalid = [
                k
                for k in ("point", "median", "mean")
                if getattr(f, k) is not None and not math.isfinite(getattr(f, k))
            ]
            reason = f.reason + (
                ("; " if f.reason else "") + "nonfinite: " + ", ".join(invalid)
                if invalid
                else ""
            )
            run.predictions.append(
                Prediction(
                    idx=p.index,
                    actual=p.actual,
                    point=_number(f.point),
                    median=_number(f.median),
                    mean=_number(f.mean),
                    status=f.status.value,
                    basis=f.basis,
                    reason=reason,
                    refitted=p.refitted if isinstance(model, RollingResult) else None,
                    fit_json=(
                        _clean(asdict(p.fit))
                        if isinstance(model, RollingResult) and p.fit is not None
                        else None
                    ),
                    fit_status=p.fit_status.value
                    if isinstance(model, RollingResult)
                    else None,
                    u=_number(getattr(p, "u", None)),
                    logpdf=_number(getattr(p, "logpdf", None)),
                )
            )
        _metric_rows(run, "all", model.metrics)
        if common is not None and name in common.common:
            _metric_rows(run, "common", common.common[name])
        if common is not None and name in common.comparable:
            _metric_rows(run, "comparable", common.comparable[name])
    session.flush()
    return exp.id


def load_experiment(session: Session, experiment_id: int) -> dict[str, Any]:
    """Load a persisted experiment into a detached mapping.

    Numeric likelihood fields recorded as NaN or infinities are restored from the
    explicit markers; undefined metric and prediction values remain None.
    """
    exp = session.get(Experiment, experiment_id)
    if exp is None:
        raise LookupError(f"unknown experiment: {experiment_id}")
    dataset = session.get(Dataset, exp.dataset_id)
    runs = {}
    for run in sorted(exp.runs, key=lambda item: item.id):
        metrics = {}
        for metric in run.metrics:
            metrics.setdefault(metric.scope, {})[metric.name] = {
                "value": metric.value,
                "n_used": metric.n_used,
                "n_total": metric.n_total,
                "n_missing_pred": metric.n_missing_pred,
                "n_ae_undefined": metric.n_ae_undefined,
            }

        def restore(key, run=run):
            marker = run.nonfinite_json.get(key)
            return float(marker) if marker else getattr(run, key)

        runs[run.model] = {
            "status": run.status,
            "params": run.params_json,
            "std_err": run.std_err_json,
            "log_lik": restore("log_lik"),
            "aic": restore("aic"),
            "elapsed_s": restore("elapsed_s"),
            "warnings": run.warnings_json,
            "solver": run.solver,
            "n_obs": run.n_obs,
            "tuning": run.tuning_json,
            "curve": run.curve_json,
            "metrics": metrics,
            "predictions": [
                {
                    "index": p.idx,
                    "actual": p.actual,
                    "point": p.point,
                    "median": p.median,
                    "mean": p.mean,
                    "status": p.status,
                    "basis": p.basis,
                    "reason": p.reason,
                    "refitted": p.refitted,
                    "fit_status": p.fit_status,
                    "fit": p.fit_json,
                    "u": p.u,
                    "logpdf": p.logpdf,
                }
                for p in sorted(run.predictions, key=lambda x: x.idx)
            ],
        }
    return {
        "id": exp.id,
        "dataset": dataset.name,
        "dataset_sha256": exp.dataset_sha256,
        "mode": exp.mode,
        "spec": exp.spec_json,
        "seed": exp.seed,
        "git_commit": exp.git_commit,
        "started_at": exp.started_at.replace(tzinfo=UTC),
        "finished_at": exp.finished_at.replace(tzinfo=UTC),
        "status": exp.status,
        "common": exp.common_json,
        "prequential_available": exp.prequential_available,
        "runs": runs,
    }


def dataset_names(session: Session) -> list[str]:
    """Registry datasets plus everything stored in the database, deduplicated."""
    stored = session.scalars(select(Dataset.name)).all()
    return sorted(set(list_datasets()) | set(stored))


def dataset_source(session: Session, name: str) -> str:
    """``builtin`` for registry datasets, ``upload`` for database-only ones."""
    return "builtin" if name in set(list_datasets()) else "upload"


class DatasetInUseError(ValueError):
    """The dataset still has saved experiments; ``count`` says how many."""

    def __init__(self, name: str, count: int) -> None:
        super().__init__(f"数据集 {name} 已被 {count} 个实验使用")
        self.count = count


def _delete_notes(session: Session, kind: str, object_id: str) -> None:
    session.execute(
        delete(Annotation).where(
            Annotation.object_kind == kind, Annotation.object_id == object_id
        )
    )


def delete_uploaded_dataset(
    session: Session, name: str, *, with_experiments: bool = False
) -> int:
    """Delete an uploaded dataset and its notes; return the number of experiments removed.

    Raises PermissionError for registry datasets, LookupError when the name is unknown
    and DatasetInUseError when experiments exist and ``with_experiments`` is false.
    """
    if dataset_source(session, name) == "builtin":
        raise PermissionError(name)
    dataset = session.scalar(select(Dataset).where(Dataset.name == name))
    if dataset is None:
        raise LookupError(name)
    experiments = list(
        session.scalars(select(Experiment).where(Experiment.dataset_id == dataset.id))
    )
    if experiments and not with_experiments:
        raise DatasetInUseError(name, len(experiments))
    for experiment in experiments:
        _delete_notes(session, "experiment", str(experiment.id))
        session.delete(experiment)
    session.flush()
    _delete_notes(session, "dataset", name)
    session.delete(dataset)
    session.flush()
    return len(experiments)


def load_stored_dataset(session: Session, name: str) -> EventData | GroupedData:
    """Rebuild a dataset from the stored observations, without touching the registry.

    Used for uploaded datasets, and for experiments on any dataset that only exists
    in the database. Raises LookupError when the name is unknown.
    """
    dataset = session.scalar(select(Dataset).where(Dataset.name == name))
    if dataset is None:
        raise LookupError(name)
    rows = sorted(dataset.observations, key=lambda row: row.idx)
    if not rows:
        raise ValueError(f"数据集 {name} 没有观测记录")
    meta = DatasetMeta(
        dataset.name,
        dataset.source or "unspecified",
        dataset.license or "unspecified",
        DataKind(dataset.data_kind),
        dataset.censor_time is not None,
        dataset.notes or "",
    )
    if all(row.value is not None for row in rows):
        return from_intervals(
            [float(row.value) for row in rows],
            dataset.censor_time,
            unit=dataset.unit,
            meta=meta,
        )
    if all(row.count is not None for row in rows):
        edges = [float(row.t_start) for row in rows] + [float(rows[-1].t_end)]
        return from_grouped(
            edges,
            [int(row.count) for row in rows],
            unit=dataset.unit,
            meta=meta,
        )
    raise ValueError(f"数据集 {name} 的观测记录不一致")


def store_uploaded_dataset(
    session: Session,
    *,
    name: str,
    data: EventData | GroupedData,
    sha256: str,
    notes: str = "",
) -> Dataset:
    """Insert an uploaded dataset and its observations; caller owns the transaction.

    Values are stored exactly as supplied (red line 6); no smoothing, sorting or
    clipping happens here.
    """
    if isinstance(data, EventData):
        censor_time = float(data.end_time - data.times[-1])
        censor_time = censor_time if censor_time > 0 else None
        data_kind = DataKind.INTERFAILURE_TIMES
        n_failures = data.n
    else:
        censor_time = None
        data_kind = DataKind.GROUPED_COUNTS
        n_failures = int(sum(data.counts))
    dataset = Dataset(
        name=name,
        data_kind=data_kind.value,
        unit=data.unit,
        n_failures=n_failures,
        censor_time=censor_time,
        source="upload",
        license="用户上传",
        sha256=sha256,
        notes=notes,
        imported_at=datetime.now(UTC).replace(tzinfo=None),
    )
    session.add(dataset)
    session.flush()
    if isinstance(data, EventData):
        for index, (end, interval) in enumerate(
            zip(data.times, data.intervals, strict=True), 1
        ):
            session.add(
                Observation(
                    dataset_id=dataset.id,
                    idx=index,
                    t_start=float(end - interval),
                    t_end=float(end),
                    value=float(interval),
                    count=None,
                )
            )
    else:
        for index, count in enumerate(data.counts, 1):
            session.add(
                Observation(
                    dataset_id=dataset.id,
                    idx=index,
                    t_start=float(data.edges[index - 1]),
                    t_end=float(data.edges[index]),
                    value=None,
                    count=int(count),
                )
            )
    session.flush()
    return dataset
