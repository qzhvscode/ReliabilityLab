"""One-command pipeline: data → models → evaluations → figures → report."""

from __future__ import annotations

import csv
import math
import platform
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path

import numpy as np

from reliabilitylab.data.contracts import EventData, GroupedData
from reliabilitylab.data.eda import EdaReport, summarize
from reliabilitylab.data.registry import dataset_sha256, load_dataset
from reliabilitylab.decision.conclusion import SUPPORTED, ConclusionCard, conclusion_card
from reliabilitylab.ensemble.audit import AuditReport, AuditSpec
from reliabilitylab.ensemble.rolling import combine_all
from reliabilitylab.experiment import ExperimentSpec, model_registry, run_audit, run_experiment
from reliabilitylab.models.base import FitResult, FitStatus
from reliabilitylab.models.registry import builtin_registry
from reliabilitylab.solvers import default_fit_config
from reliabilitylab.validation.holdout import HoldoutResult, HoldoutSpec
from reliabilitylab.validation.metrics import MetricSet
from reliabilitylab.validation.prequential import ModelQuality, plr, prequential_table
from reliabilitylab.validation.profile import Profile, Surface, go_profile, jm_profile
from reliabilitylab.validation.recommend import Recommendation, recommend, training_slice
from reliabilitylab.validation.residuals import ResidualTest, residual_tests
from reliabilitylab.validation.rolling import (
    CommonBoard,
    RollingResult,
    RollingSpec,
    compare_rolling,
)
from reliabilitylab.viz.diagnostics import plot_accuracy_bars, plot_residual_distributions
from reliabilitylab.viz.eda_plots import plot_eda
from reliabilitylab.viz.model_plots import plot_board, plot_rolling
from reliabilitylab.viz.prequential_plots import plot_plr, plot_u_values, plot_y_plot
from reliabilitylab.viz.profile_plots import plot_profile, plot_surface

GROUPED_MODELS = ("go", "iss")
PACKAGES = (
    "numpy",
    "scipy",
    "statsmodels",
    "matplotlib",
    "pandas",
    "scikit-learn",
    "reliabilitylab",
)


@dataclass(frozen=True)
class RunSpec:
    """Dataset, windows, models and output location for one report run."""

    dataset: str
    models: tuple[str, ...] | None = None
    n_train: int | None = None
    n_test: int | None = None
    start: int | None = None
    tune: bool = False
    seed: int = 0
    out: Path = Path("reports")
    save: bool = False


@dataclass
class RunReport:
    """Everything the HTML report needs, all produced by this run."""

    spec: RunSpec
    data: EventData | GroupedData
    eda: EdaReport
    grouped: bool
    models: dict[str, object] = field(default_factory=dict)
    fits: dict[str, FitResult] = field(default_factory=dict)
    holdout: dict[str, HoldoutResult] = field(default_factory=dict)
    rolling: dict[str, RollingResult] = field(default_factory=dict)
    ensembles: dict[str, RollingResult] = field(default_factory=dict)
    board: CommonBoard | None = None
    audit: AuditReport | None = None
    residuals: dict[str, ResidualTest] = field(default_factory=dict)
    prequential: list[ModelQuality] = field(default_factory=list)
    plr_matrix: dict[tuple[str, str], float] = field(default_factory=dict)
    prequential_reference: str = ""
    profiles: list[Profile] = field(default_factory=list)
    surface: Surface | None = None
    conclusions: list[ConclusionCard] = field(default_factory=list)
    conclusion_mission: float | None = None
    figures: dict[str, list[Path]] = field(default_factory=dict)
    holdout_spec: HoldoutSpec | None = None
    rolling_start: int | None = None
    seconds: float = 0.0
    commit: str | None = None
    dataset_sha256: str = ""
    recommendation: Recommendation | None = None
    database: str = "未请求保存"
    saved_id: int | None = None
    csv: list[Path] = field(default_factory=list)

    def versions(self) -> dict[str, str]:
        """Runtime versions plus the OS, which changes BP/SVR convergence."""
        values = {"python": platform.python_version(), "os": platform.platform()}
        for name in PACKAGES:
            try:
                values[name] = metadata.version(name)
            except metadata.PackageNotFoundError:
                values[name] = "未安装"
        return values


def _resolve_models(spec: RunSpec, grouped: bool) -> list[str]:
    registry = model_registry()
    if spec.models:
        names = [key.strip().lower() for key in spec.models]
    elif grouped:
        names = [key for key in GROUPED_MODELS if key in registry]
    else:
        names = list(builtin_registry())
    unknown = [name for name in names if name not in registry]
    if unknown:
        raise ValueError(f"unknown models: {', '.join(unknown)}")
    if not names:
        raise ValueError("no model selected")
    return names


def _holdout_window(data: EventData, spec: RunSpec) -> tuple[int, int]:
    n = data.n
    n_test = spec.n_test if spec.n_test else max(1, round(0.25 * n))
    n_train = spec.n_train if spec.n_train else n - n_test
    if n_train < 1 or n_test < 1 or n_train + n_test > n:
        raise ValueError("invalid training/test window")
    return n_train, n_test


def run(spec: RunSpec, saver=None) -> RunReport:
    """Execute every stage once and keep the objects the report renders.

    ``saver`` is an optional callable ``(ExperimentResult) -> int``; the core
    package never imports the persistence API, so callers supply it.
    """
    started = time.perf_counter()
    data = load_dataset(spec.dataset)
    eda = summarize(data)
    grouped = isinstance(data, GroupedData)
    names = _resolve_models(spec, grouped)
    out = Path(spec.out)
    figures = {"eda": plot_eda(data, eda, out / "figures")}
    report = RunReport(
        spec=spec,
        data=data,
        eda=eda,
        grouped=grouped,
        commit=_commit(),
        dataset_sha256=dataset_sha256(spec.dataset),
    )

    if grouped:
        report.recommendation = recommend(data, scope="full_data")
        registry = model_registry()
        config = default_fit_config(spec.seed)
        for key in names:
            model = registry[key]()
            report.models[key.upper()] = model
            report.fits[key.upper()] = model.fit(data, config)
    else:
        n_train, n_test = _holdout_window(data, spec)
        holdout = run_experiment(
            ExperimentSpec(
                spec.dataset,
                tuple(names),
                "holdout",
                n_train=n_train,
                n_test=n_test,
                tune=spec.tune,
                seed=spec.seed,
            )
        )
        report.recommendation = recommend(training_slice(data, n_train), scope="training_segment")
        report.holdout_spec = HoldoutSpec(n_train, n_test)
        report.holdout = dict(holdout.results)
        report.models.update(holdout.models)
        report.fits = {name: result.fit for name, result in holdout.results.items()}
        figures["holdout"] = plot_board(
            data, report.holdout_spec, holdout.models, report.holdout, out / "figures"
        )

        start = spec.start if spec.start else max(math.ceil(data.n / 2), 20)
        rolling = run_experiment(
            ExperimentSpec(
                spec.dataset,
                tuple(names),
                "rolling",
                rolling=RollingSpec(start),
                tune=spec.tune,
                seed=spec.seed,
            ),
            record_logpdf=True,
            record_prequential=True,
        )
        report.rolling_start = start
        report.rolling = dict(rolling.results)
        report.ensembles = combine_all(rolling.results)
        report.rolling.update(report.ensembles)
        report.board = compare_rolling(report.rolling)
        report.audit = run_audit(spec.dataset, AuditSpec(n_train, n_test, seed=spec.seed), names)
        report.residuals = residual_tests(report.rolling)
        report.prequential, report.plr_matrix = prequential_table(rolling.results)
        reference = "GO" if "GO" in rolling.results else next(iter(rolling.results))
        report.prequential_reference = reference
        curves = []
        for name, result in rolling.results.items():
            if name == reference:
                continue
            right = [point.logpdf for point in rolling.results[reference].points]
            left = [point.logpdf for point in result.points]
            steps = [point.index for point in result.points]
            usable = [
                (index, a, b)
                for index, a, b in zip(steps, left, right, strict=True)
                if a is not None and b is not None
            ]
            if len(usable) < 3:
                continue
            curves.append(
                plr(
                    [a for _, a, _ in usable],
                    [b for _, _, b in usable],
                    [index for index, _, _ in usable],
                    (name, reference),
                )
            )
        prequential_figures = []
        if curves:
            prequential_figures.append(plot_plr(curves, out / "figures", reference))
        from reliabilitylab.validation.prequential import u_plot, y_plot

        for name, result in rolling.results.items():
            values = [point.u for point in result.points if point.u is not None]
            if len(values) < 3:
                continue
            prequential_figures.append(plot_u_values(values, u_plot(values), out / "figures", name))
            try:
                prequential_figures.append(plot_y_plot(y_plot(values), out / "figures", name))
            except ValueError:
                continue
        figures["prequential"] = prequential_figures
        try:
            go_a, go_b, surface = go_profile(data, n_train)
            report.profiles = [go_a, go_b, jm_profile(data, n_train)]
            report.surface = surface
            profile_figures = [
                plot_profile(go_a, out / "figures"),
                plot_profile(go_b, out / "figures"),
            ]
            if surface.a_values:
                profile_figures.insert(0, plot_surface(surface, out / "figures"))
            profile_figures.append(plot_profile(report.profiles[2], out / "figures"))
            figures["profile"] = profile_figures
        except ValueError:
            pass
        order = sorted(
            report.rolling,
            key=lambda name: (
                report.board.ranks.get(name) is None,
                report.board.ranks.get(name) or 10**6,
                name,
            ),
        )
        figures["rolling"] = plot_rolling(report.rolling, out / "figures")
        figures["accuracy"] = [
            plot_accuracy_bars(report.board.common, out / "figures", order=order)
        ]
        figures["residuals"] = [
            plot_residual_distributions(report.rolling, out / "figures", order=order)
        ]
        mission = float(np.median(data.intervals))
        report.conclusion_mission = mission
        report.conclusions = _conclusions(data, report.recommendation, spec, mission)
        if spec.save:
            report.database, report.saved_id = _save(spec, holdout, saver)
    report.figures = figures
    report.csv = _export_tables(report, out)
    report.seconds = time.perf_counter() - started
    return report


def _conclusions(
    data: EventData,
    recommendation: Recommendation | None,
    spec: RunSpec,
    mission: float,
) -> list[ConclusionCard]:
    """One card per primary classic model from H2 whose full-data fit is OK.

    The recommendation is made on the training segment; the card itself is a
    release decision and therefore uses every observation up to ``T``. Models
    whose fit is not OK are skipped by ``conclusion_card`` with a reason.
    """
    if recommendation is None:
        return []
    names = [
        item.model
        for item in recommendation.recommended
        if item.role == "primary" and item.model.upper() in SUPPORTED
    ]
    cards = []
    for name in dict.fromkeys(names):
        try:
            cards.append(
                conclusion_card(
                    data,
                    name,
                    mission=mission,
                    dataset=spec.dataset,
                    bootstrap=200,
                    seed=spec.seed,
                )
            )
        except ValueError:
            continue
    return cards


def _commit() -> str | None:
    from reliabilitylab.experiment import _commit as commit

    return commit()


def _save(spec: RunSpec, result, saver) -> tuple[str, int | None]:
    """Optional persistence; never fatal when the database is not configured."""
    import os

    if saver is None:
        return "--save 需要安装并配置数据库支持（未找到保存钩子），已跳过", None
    if not os.environ.get("DATABASE_URL") and not os.environ.get("RLAB_MYSQL_URL"):
        return "--save 已跳过：未配置 DATABASE_URL / RLAB_MYSQL_URL", None
    try:
        return "已写入数据库", int(saver(result))
    except Exception as exc:  # noqa: BLE001 - report the reason instead of crashing
        return f"--save 失败，已跳过：{type(exc).__name__}: {exc}", None


def _write_csv(path: Path, headers: list[str], rows: list[list[object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        for row in rows:
            writer.writerow(["" if value is None else value for value in row])


METRIC_HEADERS = ["model", "rank", "MAE", "AE", "MSPE", "RMSE", "R2", "n_used", "n_missing"]


def _export_tables(report: RunReport, out: Path) -> list[Path]:
    """Write the metric tables the report shows, for spreadsheet use."""
    paths = []
    if report.holdout:
        rows = [
            [
                name,
                result.metrics.n_used,
                result.metrics.mae,
                result.metrics.ae,
                result.metrics.mspe,
                result.metrics.rmse,
                result.metrics.r2,
                result.metrics.n_used,
                result.metrics.n_missing_pred,
            ]
            for name, result in report.holdout.items()
        ]
        paths.append(out / "metrics_holdout.csv")
        _write_csv(paths[-1], METRIC_HEADERS, rows)
    board = report.board
    if board is not None:
        for filename, ranks, values in (
            ("metrics_rolling_strict.csv", board.ranks, board.common),
            ("metrics_rolling_comparable.csv", board.comparable_ranks, board.comparable),
        ):
            rows = []
            for name in sorted(
                values, key=lambda item: (ranks[item] is None, ranks[item] or 10**6)
            ):
                row = metric_row(values[name])
                rows.append(
                    [
                        name,
                        ranks[name],
                        row["MAE"],
                        row["AE"],
                        row["MSPE"],
                        row["RMSE"],
                        row["R²"],
                        row["n_used"],
                        row["n_missing"],
                    ]
                )
            paths.append(out / filename)
            _write_csv(paths[-1], METRIC_HEADERS, rows)
    if report.residuals:
        rows = [
            [
                name,
                test.n,
                test.mean,
                test.std,
                test.skewness,
                test.ljung_box_p,
                test.ljung_box_lag,
                test.runs_z,
                test.note,
            ]
            for name, test in report.residuals.items()
        ]
        paths.append(out / "residual_tests.csv")
        _write_csv(
            paths[-1],
            ["model", "n", "mean", "std", "skewness", "ljung_box_p", "lag", "runs_z", "note"],
            rows,
        )
    if report.audit is not None:
        rows = [
            [
                row.approach,
                row.method,
                row.metrics.mae,
                row.metrics.ae,
                row.metrics.mspe,
                row.metrics.rmse,
                row.metrics.r2,
                ";".join(f"{name}={value:.6g}" for name, value in row.weights),
                row.note,
            ]
            for row in report.audit.rows
        ]
        paths.append(out / "leakage_audit.csv")
        _write_csv(
            paths[-1],
            ["approach", "method", "MAE", "AE", "MSPE", "RMSE", "R2", "weights", "note"],
            rows,
        )
    return paths


def metric_row(metrics: MetricSet) -> dict[str, object]:
    """Flatten a MetricSet for tables."""
    return {
        "MAE": metrics.mae,
        "AE": metrics.ae,
        "MSPE": metrics.mspe,
        "RMSE": metrics.rmse,
        "R²": metrics.r2,
        "n_used": metrics.n_used,
        "n_missing": metrics.n_missing_pred,
    }


def fit_status(fit: FitResult | None) -> str:
    return "—" if fit is None else fit.status.value


def is_ok(fit: FitResult | None) -> bool:
    return fit is not None and fit.status is FitStatus.OK


def now() -> datetime:
    return datetime.now(UTC)


__all__ = [
    "RunReport",
    "RunSpec",
    "fit_status",
    "is_ok",
    "metric_row",
    "now",
    "run",
]
