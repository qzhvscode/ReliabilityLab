"""Database experiment export adapter shared by the API and CLI."""

from reliabilitylab.data.contracts import EventData
from reliabilitylab.data.registry import DEFAULT_ROOT, list_datasets, load_dataset
from reliabilitylab.models.registry import builtin_registry
from reliabilitylab.report.bundle import pack_saved_experiment
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from reliabilitylab_api.config import Settings
from reliabilitylab_api.models import Dataset, Experiment
from reliabilitylab_api.repository import load_experiment, load_stored_dataset


class BundleExportError(ValueError):
    """Export refusal with a stable API code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def export_saved_bundle(session: Session, experiment_id: int) -> bytes:
    """Read stored results and exact source bytes or canonical uploaded observations."""
    try:
        detail = load_experiment(session, experiment_id)
    except LookupError:
        raise BundleExportError("unknown_experiment", "找不到实验") from None
    experiment = session.get(Experiment, experiment_id)
    stored = session.get(Dataset, experiment.dataset_id)
    if stored.sha256 != detail["dataset_sha256"]:
        raise BundleExportError("bundle_dataset_changed", "实验数据版本已改变")
    if any(name.lower() not in builtin_registry() for name in detail["spec"]["models"]):
        raise BundleExportError(
            "bundle_unsupported", "该实验未保存自定义模型的可复现快照"
        )
    name = detail["dataset"]
    normalized = name not in list_datasets()
    try:
        data = load_stored_dataset(session, name) if normalized else load_dataset(name)
        if not isinstance(data, EventData):
            raise BundleExportError("bundle_unsupported", "可复现包目前只支持事件数据")
        raw = (
            ("time\n" + "".join(f"{float(value)!r}\n" for value in data.times)).encode()
            if normalized
            else (DEFAULT_ROOT / name / "data.csv").read_bytes()
        )
        return pack_saved_experiment(detail, data, raw, normalized=normalized)
    except BundleExportError:
        raise
    except (OSError, LookupError, ValueError) as exc:
        raise BundleExportError("bundle_dataset_changed", str(exc)) from exc


def export_configured_bundle(experiment_id: int) -> bytes:
    """Resolve the CLI database through the same settings used by saved reports."""
    engine = create_engine(Settings().database_url)
    try:
        with Session(engine) as session:
            return export_saved_bundle(session, experiment_id)
    finally:
        engine.dispose()
