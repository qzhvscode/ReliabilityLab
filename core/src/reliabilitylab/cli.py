"""命令行入口：`rlab`。各子命令随任务卡逐步加入（如 `rlab data inspect`）。"""

import csv
import math
from pathlib import Path
from typing import Annotated

import numpy as np
import typer

from reliabilitylab import __version__
from reliabilitylab.data.eda import summarize
from reliabilitylab.data.registry import list_datasets, load_dataset
from reliabilitylab.viz.eda_plots import plot_eda

app = typer.Typer(help="ReliabilityLab 软件可靠性分析命令行工具", no_args_is_help=True)


@app.callback()
def main() -> None:
    """ReliabilityLab 软件可靠性分析命令行工具。"""


@app.command()
def version() -> None:
    """显示版本号。"""
    typer.echo(f"ReliabilityLab {__version__}")


@app.command("check-numbers")
def check_numbers_command(
    text: Path,
    against: Annotated[str, typer.Option("--against", help="结果目录或实验号")],
    api_url: Annotated[
        str, typer.Option("--api-url", envvar="RLAB_API_URL", help="实验号对应的 API 地址")
    ] = "http://127.0.0.1:8000",
) -> None:
    """核对文本中的数字并输出匹配位置和来源（JSON）。"""
    import json
    from dataclasses import asdict
    from decimal import Decimal, InvalidOperation
    from urllib.error import URLError
    from urllib.request import urlopen

    from reliabilitylab.decision.numbercheck import check_numbers

    def number(cell: str) -> Decimal | str:
        try:
            return Decimal(cell.strip())
        except InvalidOperation:
            return cell

    directory = Path(against)
    try:
        content = text.read_text(encoding="utf-8-sig")
        if directory.is_dir():
            result = {}
            for path in sorted(directory.rglob("*")):
                if path.suffix.lower() == ".csv" and path.is_file():
                    with path.open(encoding="utf-8-sig", newline="") as stream:
                        data = [
                            {
                                key: number(cell)
                                for key, cell in row.items()
                                if isinstance(cell, str)
                            }
                            for row in csv.DictReader(stream)
                        ]
                elif path.suffix.lower() == ".json" and path.is_file():
                    data = json.loads(path.read_text(encoding="utf-8-sig"), parse_float=Decimal)
                else:
                    continue
                result[path.relative_to(directory).as_posix()] = data
            if not result:
                raise typer.BadParameter("目录内没有 CSV 或 JSON 结果", param_hint="--against")
        elif against.isascii() and against.isdecimal():
            with urlopen(f"{api_url.rstrip('/')}/experiments/{int(against)}", timeout=10) as reply:
                result = json.load(reply, parse_float=Decimal)
        else:
            raise typer.BadParameter("请指定存在的结果目录或实验号", param_hint="--against")
    except (OSError, URLError, ValueError, csv.Error) as exc:
        raise typer.BadParameter(f"无法读取输入或结果：{exc}") from exc

    typer.echo(json.dumps(asdict(check_numbers(content, result)), ensure_ascii=False, indent=2))


data_app = typer.Typer(help="失效数据集与探索分析", no_args_is_help=True)
app.add_typer(data_app, name="data")


@data_app.command("list")
def data_list() -> None:
    """列出已安装的数据集。"""
    for name in list_datasets():
        typer.echo(name)


@data_app.command("inspect")
def data_inspect(name: str, out: Path = Path("reports")) -> None:
    """展示指定数据集摘要并保存四张图。"""
    data = load_dataset(name)
    report = summarize(data)
    typer.echo(f"数据集: {name} | 口径: {report.kind} | n: {report.n} | 单位: {report.unit}")
    typer.echo(
        f"删失: {report.censored} | 均值: {report.mean} | 中位数: {report.median} | CV: {report.cv}"
    )
    typer.echo(f"异常点数: {report.outlier_count} | 零间隔位置: {list(report.zero_indices)}")
    typer.echo(f"趋势: {report.verdict.category} | 理由: {'；'.join(report.verdict.reasons)}")
    for path in plot_eda(data, report, out):
        typer.echo(f"图: {path}")


@data_app.command("screen")
def data_screen(out: Path = Path("docs/research/screening.csv")) -> None:
    """批量筛选所有数据集；记录精度为间隔被 60 整除的比例。"""
    rows = []
    for name in list_datasets():
        r = summarize(load_dataset(name))
        finite = r.laplace[np.isfinite(r.laplace)]
        rows.append(
            {
                "名称": name,
                "口径": r.kind,
                "n": r.n,
                "末段u": float(r.laplace[-1])
                if len(r.laplace) and math.isfinite(r.laplace[-1])
                else None,
                "最大u": float(np.max(finite)) if len(finite) else None,
                "峰值位置k": r.verdict.peak_k,
                "峰后u": r.verdict.segment_u,
                "趋势类别": r.verdict.category.value,
                "推荐模型族": "/".join(r.verdict.recommended_families),
                "记录精度": r.divisible_by_60,
            }
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    typer.echo(f"已输出 {len(rows)} 条记录：{out}")


@app.command("fit")
def fit_command(
    dataset: str, model: str = typer.Option(..., "--model"), n_train: int | None = None
) -> None:
    """Fit a classical model on all or the first N observations."""
    from reliabilitylab.data.contracts import EventData, from_failure_times
    from reliabilitylab.solvers import default_fit_config

    data = load_dataset(dataset)
    if n_train is not None:
        if not isinstance(data, EventData) or n_train < 1 or n_train > data.n:
            raise typer.BadParameter("invalid event training length")
        data = from_failure_times(data.times[:n_train], unit=data.unit)
    result = _models()[model.lower()]().fit(data, default_fit_config())
    typer.echo(
        f"{result.model} status={result.status} params={result.params} "
        f"std_err={result.std_err} lnL={result.log_lik} AIC={result.aic} "
        f"warnings={result.warnings}"
    )


def _models():
    from reliabilitylab.models.arima import ARIMA
    from reliabilitylab.models.bp import BP
    from reliabilitylab.models.gm11 import GM11
    from reliabilitylab.models.go import GO
    from reliabilitylab.models.iss import ISS
    from reliabilitylab.models.jm import JM
    from reliabilitylab.models.mo import MO
    from reliabilitylab.models.svr import SVR

    return {
        "jm": JM,
        "go": GO,
        "mo": MO,
        "iss": ISS,
        "arima": ARIMA,
        "bp": BP,
        "svr": SVR,
        "gm11": GM11,
    }


def _grids():
    """Hyperparameter grids for models tuned on the training segment (``--tune``)."""
    from reliabilitylab.solvers.tuning import BP_GRID, SVR_SPACE

    return {"bp": ("grid", BP_GRID), "svr": ("pso", SVR_SPACE)}


board_app = typer.Typer(help="课件留出评测与教材复现", no_args_is_help=True)
app.add_typer(board_app, name="board")


@board_app.command("textbook")
def board_textbook() -> None:
    """Reproduce textbook JM in-sample values, with leakage clearly marked."""
    from reliabilitylab.solvers import default_fit_config
    from reliabilitylab.validation.textbook import replicate_table_6_3_6_4_gm, replicate_table_6_4

    result = replicate_table_6_4(default_fit_config())
    typer.echo(f"leakage={result.leakage} | {result.note}")
    typer.echo("index,computed,textbook,difference")
    for i, (value, reference) in enumerate(
        zip(result.calculated, result.reference, strict=True), 27
    ):
        typer.echo(f"{i},{value:.6f},{reference:.2f},{value - reference:+.6f}")
    typer.echo(f"AE (27–30, 教材四舍五入值)={result.ae:.6f}")
    for m, reference in (
        (7, (67.569140, 61.180073, 63.029223, 14.200139, 20.602674)),
        (9, (67.132947, 69.624421, 63.030928, 28.706099, 10.699666)),
    ):
        gm = replicate_table_6_3_6_4_gm(m)
        typer.echo(f"GM11 m={m} convention={gm.convention} {gm.note}")
        typer.echo(f"alpha={gm.alphas} mean={gm.mean_alpha:.6f} grade={gm.grade}")
        typer.echo("index,computed,textbook,difference,actual_based")
        for i, (x, y, z) in enumerate(
            zip(gm.textbook_intervals, reference, gm.actual_based_intervals, strict=True), 27
        ):
            typer.echo(f"{i},{x:.6f},{y:.6f},{x - y:+.6f},{z:.6f}")


@board_app.command("course")
def board_course(
    dataset: str,
    n_train: int = typer.Option(...),
    n_test: int = typer.Option(...),
    mode: str = "conditional",
    out: Path | None = None,
    models: str | None = typer.Option(None, "--models", help="逗号分隔，如 jm,go,arima；默认全部"),
    tune: bool = typer.Option(False, "--tune", help="BP/SVR 在训练段内部的验证尾段上寻优"),
) -> None:
    """Evaluate registered models on the same chronological holdout window."""
    from dataclasses import asdict

    from reliabilitylab.data.contracts import EventData
    from reliabilitylab.experiment import ExperimentSpec, model_registry, run_experiment
    from reliabilitylab.models.base import PredStatus
    from reliabilitylab.models.datadriven import NEGATIVE
    from reliabilitylab.validation.holdout import HoldoutSpec
    from reliabilitylab.viz.model_plots import plot_board

    data = load_dataset(dataset)
    if not isinstance(data, EventData):
        raise typer.BadParameter("board requires event data")
    registry = model_registry()
    chosen = [m.strip().lower() for m in models.split(",")] if models else list(registry)
    experiment = run_experiment(
        ExperimentSpec(
            dataset, tuple(chosen), "holdout", n_train, n_test, tune=tune, holdout_mode=mode
        )
    )
    spec = HoldoutSpec(n_train, n_test, mode)
    models = experiment.models
    results = experiment.results
    for name, record in experiment.tuning.items():
        if record.get("kind") == "hyperparameter_search":
            typer.echo(
                f"{name} 寻优（仅训练段，验证尾段 {record['n_validation']} 个）："
                f"{record['best']}，式6.55 适应度 {record['fitness']:.4g}"
            )
    rows, metrics = [], []
    for name, result in results.items():
        for point in result.points:
            f = point.forecast
            rows.append(
                dict(
                    model=name,
                    index=point.index,
                    actual=point.actual,
                    median=f.median,
                    mean=f.mean,
                    predicted=point.predicted,
                    status=f.status.value,
                    basis=f.basis,
                    reason=f.reason,
                )
            )
        metrics.append(
            dict(
                model=name,
                basis="/".join(sorted({p.forecast.basis for p in result.points})),
                **asdict(result.metrics),
                no_finite_median=sum(
                    p.forecast.status is PredStatus.NO_FINITE_MEDIAN for p in result.points
                ),
                n_negative=sum(p.forecast.reason == NEGATIVE for p in result.points),
                n_boundary=sum("boundary_estimate" in p.forecast.reason for p in result.points),
                fit_status=result.fit.status.value,
            )
        )
    for label, table in (("逐点预测", rows), ("指标", metrics)):
        typer.echo(label)
        typer.echo(",".join(table[0]))
        for row in table:
            typer.echo(",".join(str(v) if v is not None else "" for v in row.values()))
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        for filename, table in (("predictions.csv", rows), ("metrics.csv", metrics)):
            with (out / filename).open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(table[0]))
                writer.writeheader()
                writer.writerows(table)
        for path in plot_board(data, spec, models, results, out):
            typer.echo(f"图: {path}")


@board_app.command("rolling")
def board_rolling(
    dataset: str,
    start: int | None = None,
    refit_every: int = 1,
    models: str | None = None,
    tune: bool = False,
    ensemble: bool = typer.Option(
        False, "--ensemble", help="附加四种组合模型（ENS-EQ/MSE/VAR/PLR）"
    ),
    members: str | None = typer.Option(
        None, "--members", help="组合成员，逗号分隔；默认全部单模型"
    ),
    out: Path | None = None,
) -> None:
    """Run H1 rolling evaluation and rank on common scoring points."""
    from dataclasses import asdict

    from reliabilitylab.experiment import ExperimentSpec, model_registry, run_experiment
    from reliabilitylab.validation.rolling import RollingSpec, compare_rolling
    from reliabilitylab.viz.model_plots import plot_rolling

    registry = model_registry()
    names = tuple(m.strip().lower() for m in models.split(",")) if models else tuple(registry)
    try:
        result = run_experiment(
            ExperimentSpec(
                dataset, names, "rolling", rolling=RollingSpec(start, refit_every), tune=tune
            ),
            record_logpdf=ensemble,
        )
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    if members and not ensemble:
        raise typer.BadParameter("--members 需要与 --ensemble 一起使用")
    results = dict(result.results)
    if ensemble:
        from reliabilitylab.ensemble.rolling import combine_all

        chosen = tuple(name.strip().upper() for name in members.split(",")) if members else None
        try:
            combined = combine_all(results, members=chosen)
        except ValueError as exc:
            raise typer.BadParameter(str(exc)) from exc
        results.update(combined)
        for name, run in combined.items():
            typer.echo(f"{name} 组合: {run.tuning['ensemble']}")
    board = compare_rolling(results)
    rows = []
    for name, run in results.items():
        if name in result.tuning:
            typer.echo(f"{name} 初始段: {result.tuning[name]}")
        for p in run.points:
            f = p.forecast
            rows.append(
                dict(
                    model=name,
                    index=p.index,
                    actual=p.actual,
                    point=f.point,
                    median=f.median,
                    mean=f.mean,
                    status=f.status.value,
                    basis=f.basis,
                    reason=f.reason,
                    refitted=p.refitted,
                    fit_status=p.fit_status.value,
                    weights=";".join(
                        f"{key}={value:.6g}" for key, value in (p.weights or {}).items()
                    ),
                    members=";".join(p.members),
                )
            )

    def boundary_count(name, indices):
        wanted = set(indices)
        return sum(
            p.index in wanted
            and p.forecast.status.value == "ok"
            and "boundary_estimate" in p.forecast.reason
            for p in results[name].points
        )

    individual = [
        dict(
            model=name,
            n_boundary=boundary_count(name, [p.index for p in results[name].points]),
            **asdict(metric),
        )
        for name, metric in board.individual.items()
    ]
    common = [
        dict(
            model=name,
            rank=board.ranks[name],
            n_boundary=boundary_count(name, board.indices),
            **asdict(metric),
        )
        for name, metric in board.common.items()
    ]
    comparable = [
        dict(
            model=name,
            rank=board.comparable_ranks[name],
            n_boundary=boundary_count(name, board.comparable_indices),
            **asdict(metric),
        )
        for name, metric in board.comparable.items()
    ]
    excluded = [
        dict(model=name, coverage=coverage, reason="覆盖不足，未参与可比排名")
        for name, coverage in board.excluded.items()
    ]
    for label, table in (
        ("逐点预测", rows),
        ("各自指标", individual),
        ("严格共同点评分和排名（按 MAE 升序）", common),
        ("可比共同点评分和排名（按 MAE 升序）", comparable),
        ("覆盖不足的模型", excluded),
    ):
        typer.echo(label)
        if table:
            typer.echo(",".join(table[0]))
            for row in table:
                typer.echo(",".join(str(v) if v is not None else "" for v in row.values()))
        else:
            typer.echo("无")
    typer.echo(
        f"共同评分点数（严格）: {len(board.indices)}；"
        f"可比共同点: {len(board.comparable_indices)}；{board.warning}"
    )
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        for filename, table, fields in (
            ("rolling_predictions.csv", rows, None),
            ("rolling_individual.csv", individual, None),
            ("rolling_common.csv", common, None),
            (
                "rolling_comparable.csv",
                comparable,
                list(common[0]) if common else ["model", "rank", "n_boundary"],
            ),
            ("rolling_excluded.csv", excluded, ["model", "coverage", "reason"]),
        ):
            with (out / filename).open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(table[0]) if table else fields)
                writer.writeheader()
                writer.writerows(table)
        for path in plot_rolling(results, out):
            typer.echo(f"图: {path}")


audit_app = typer.Typer(help="H5 数据泄漏审计", no_args_is_help=True)
app.add_typer(audit_app, name="audit")

APPROACH_LABELS = {
    "A": "A 泄漏（测试段定权）",
    "B": "B 静态无泄漏（训练段验证尾段）",
    "C": "C 动态无泄漏（逐步滚动）",
}

METHOD_LABELS = {"equal": "等权", "mse": "均方误差倒数", "var": "方差倒数", "plr": "序列似然比"}


@audit_app.command("leakage")
def audit_leakage(
    dataset: str,
    n_train: Annotated[int, typer.Option("--n-train", help="训练段失效间隔数")],
    n_test: Annotated[int, typer.Option("--n-test", help="测试段失效间隔数")],
    tail: Annotated[int, typer.Option("--tail", help="验证尾段长度；0 表示按训练段的 20%")] = 0,
    models: Annotated[
        str | None, typer.Option("--models", help="成员，逗号分隔；默认全部模型")
    ] = None,
    out: Annotated[Path | None, typer.Option("--out", help="输出目录（CSV）")] = None,
) -> None:
    """Compare leaky, static-honest and dynamic-honest combination weights."""
    from dataclasses import asdict

    from reliabilitylab.ensemble.audit import AuditSpec, improvement
    from reliabilitylab.experiment import run_audit

    names = [name.strip() for name in models.split(",")] if models else None
    spec = AuditSpec(n_train, n_test, tail)
    try:
        report = run_audit(dataset, spec, names)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc

    best_name, best = report.best_single()
    typer.echo(f"数据集: {dataset}；训练 {n_train}；测试 {n_test}；验证尾段 {spec.resolved_tail()}")
    typer.echo(f"成员: {', '.join(report.members)}")
    typer.echo("各模型测试段指标（按 MAE 升序；coverage 为有效点占测试段的比例）")
    typer.echo("model,mae,ae,mspe,rmse,r2,n_used,coverage,n_missing_pred")
    for name, metric in sorted(
        report.single.items(),
        key=lambda item: (item[1].mae is None, item[1].mae if item[1].mae else math.inf),
    ):
        coverage = report.coverage(name)
        typer.echo(
            f"{name},{metric.mae},{metric.ae},{metric.mspe},{metric.rmse},{metric.r2},"
            f"{metric.n_used},{'' if coverage is None else f'{coverage:.2f}'},"
            f"{metric.n_missing_pred}"
        )
    typer.echo(
        f"最优单模型（覆盖率 ≥ 50%）: {best_name}（MAE {best.mae}，"
        f"覆盖 {report.coverage(best_name):.2f}）"
    )

    typer.echo("三种做法 × 四种权重")
    typer.echo("approach,method,mae,ae,mspe,rmse,r2,weights,note")
    for row in report.rows:
        values = asdict(row.metrics)
        weights = ";".join(f"{name}={value:.4g}" for name, value in row.weights)
        typer.echo(
            f"{row.approach},{row.method},{values['mae']},{values['ae']},{values['mspe']},"
            f"{values['rmse']},{values['r2']},{weights},{row.note}"
        )

    typer.echo("泄漏带来的虚假提升（MAE，相对最优单模型）")
    typer.echo("method,mae_A,mae_B,mae_C,impr_A,impr_B,impr_C,vanished_B,vanished_C")
    for method in spec.methods:
        leaky = report.row("A", method).metrics
        if leaky.mae is None:
            continue
        honest_b = report.row("B", method).metrics
        honest_c = report.row("C", method).metrics
        impr_a = improvement(leaky, best)
        impr_b = improvement(honest_b, best)
        impr_c = improvement(honest_c, best)
        vanished_b = impr_a - impr_b if impr_a is not None and impr_b is not None else None
        vanished_c = impr_a - impr_c if impr_a is not None and impr_c is not None else None
        typer.echo(
            f"{method},{leaky.mae},{honest_b.mae},{honest_c.mae},"
            f"{impr_a},{impr_b},{impr_c},{vanished_b},{vanished_c}"
        )
    typer.echo(
        "说明：impr_X = (最优单模型 MAE − X 的 MAE) / 最优单模型 MAE；"
        "vanished_X = impr_A − impr_X，即无泄漏做法中消失的那部分优势。"
    )

    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        with (out / "leakage_audit.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(
                ["approach", "method", "mae", "ae", "mspe", "rmse", "r2", "weights", "note"]
            )
            for row in report.rows:
                values = asdict(row.metrics)
                writer.writerow(
                    [
                        row.approach,
                        row.method,
                        values["mae"],
                        values["ae"],
                        values["mspe"],
                        values["rmse"],
                        values["r2"],
                        ";".join(f"{name}={value:.6g}" for name, value in row.weights),
                        row.note,
                    ]
                )
        typer.echo(f"表: {out / 'leakage_audit.csv'}")


def _saver():
    """Return an optional persistence hook, if one is installed.

    The lookup is deliberately dynamic: the core package must not carry a static
    dependency on the persistence API (import-linter contract ``核心不得依赖持久化 API``).
    """
    from importlib import import_module
    from importlib.metadata import entry_points

    for entry in entry_points(group="reliabilitylab.savers"):
        return entry.load()
    try:
        module = import_module("reliabilitylab_api.save_hook")
    except ModuleNotFoundError:
        return None
    return module.save_run


@app.command("run")
def run_report(
    dataset: Annotated[str, typer.Option("--dataset", help="数据集名称，例如 sys1 或 ntds")],
    models: Annotated[str, typer.Option("--models", help="模型，逗号分隔或 all")] = "all",
    n_train: Annotated[int | None, typer.Option("--n-train", help="留出训练段长度")] = None,
    n_test: Annotated[int | None, typer.Option("--n-test", help="留出测试段长度")] = None,
    start: Annotated[int | None, typer.Option("--start", help="滚动起点 n₀")] = None,
    tune: Annotated[
        bool, typer.Option("--tune", help="对 BP 与 SVR 做训练段内的超参数搜索")
    ] = False,
    out: Annotated[
        Path | None, typer.Option("--out", help="输出目录，默认 reports/<数据集>")
    ] = None,
    save: Annotated[bool, typer.Option("--save", help="写入数据库；未配置时提示并跳过")] = False,
    bundle_ready: Annotated[
        bool, typer.Option("--bundle-ready", help="保存可复现包需要的逐点回放资料")
    ] = False,
) -> None:
    """Run every stage once and write a single-file HTML report."""
    from reliabilitylab.report import RunSpec, run, write

    chosen = (
        None
        if models.strip().lower() in ("", "all")
        else tuple(name.strip() for name in models.split(","))
    )
    target = out if out is not None else Path("reports") / dataset
    spec = RunSpec(dataset, chosen, n_train, n_test, start, tune, 0, target, save, bundle_ready)
    try:
        report = run(spec, saver=_saver() if save else None)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    path = write(report, target / "report.html")
    typer.echo(f"报告: {path}")
    typer.echo(f"用时: {report.seconds:.1f} 秒；图: {target / 'figures'}")
    if save:
        typer.echo(f"数据库: {report.database}")


bundle_app = typer.Typer(help="导出和校验可复现包", no_args_is_help=True)
app.add_typer(bundle_app, name="bundle")


@bundle_app.command("export")
def bundle_export(
    report_dir: Annotated[Path | None, typer.Option("--report-dir")] = None,
    out: Annotated[Path, typer.Option("--out")] = Path("experiment.zip"),
    experiment: Annotated[int | None, typer.Option("--experiment", min=1)] = None,
) -> None:
    """导出报告目录或数据库里的实验。"""
    from importlib import import_module

    from reliabilitylab.report.bundle import pack_report

    if (report_dir is None) == (experiment is None):
        raise typer.BadParameter("请选择 --report-dir 或 --experiment 之一")
    try:
        if report_dir is not None:
            pack_report(report_dir, out)
        else:
            try:
                hook = import_module("reliabilitylab_api.bundle_hook")
            except ModuleNotFoundError as exc:
                if exc.name not in ("reliabilitylab_api", "reliabilitylab_api.bundle_hook"):
                    raise
                raise ValueError("数据库导出需要安装 reliabilitylab-api") from exc
            archive = hook.export_configured_bundle(experiment)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(archive)
    except (OSError, ValueError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(str(out))


@bundle_app.command("verify")
def bundle_verify(archive: Path) -> None:
    """先校验 CSV，再重跑并逐点比对包内实验。"""
    import json

    from reliabilitylab.report.bundle import verify_bundle

    try:
        result = verify_bundle(archive)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    if not result["consistent"]:
        raise typer.Exit(1)


models_app = typer.Typer(help="离线候选模型库")
app.add_typer(models_app, name="models")


@models_app.command("catalog")
def models_catalog() -> None:
    """List the full locally verified formula catalog."""
    import json
    from dataclasses import asdict

    from reliabilitylab.models.catalog import CATALOG

    typer.echo(json.dumps([asdict(item) for item in CATALOG], ensure_ascii=False, indent=2))


@models_app.command("replay")
def replay_advised_model(experiment_json: Path) -> None:
    """Repeat a built-in dataset experiment from saved REST detail and formula snapshots."""
    import json

    from reliabilitylab.data.registry import dataset_sha256
    from reliabilitylab.experiment import ExperimentSpec, run_experiment
    from reliabilitylab.validation.rolling import RollingSpec

    try:
        detail = json.loads(experiment_json.read_text(encoding="utf-8-sig"))
        raw = detail["spec"].copy()
        if raw["rolling"] is not None:
            raw["rolling"] = RollingSpec(**raw["rolling"])
        raw["models"] = tuple(raw["models"])
        spec = ExperimentSpec(**raw)
        if dataset_sha256(spec.dataset) != detail["dataset_sha256"]:
            raise ValueError("本地数据版本与实验记录不一致")
        result = run_experiment(spec)
    except (KeyError, TypeError, ValueError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    output = {
        "evaluation": "选定之后的评估",
        "evaluation_target": spec.evaluation_target,
        "models": {
            name: {
                "status": row.fit.status.value if row.fit else "failed",
                "params": row.fit.params if row.fit else {},
                "mae": row.metrics.mae,
            }
            for name, row in result.results.items()
        },
    }
    typer.echo(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False))


@app.command("advise")
def advise_models(
    dataset: str,
    n_train: int = typer.Option(..., "--n-train", min=2),
    tags: str = typer.Option("", "--tags"),
    trend: str | None = typer.Option(None, "--trend"),
) -> None:
    """Rank offline formulas on the validation tail within the training prefix."""
    import json
    from dataclasses import asdict

    from reliabilitylab.data.contracts import GroupedData
    from reliabilitylab.data.registry import load_dataset
    from reliabilitylab.models.catalog import match_catalog
    from reliabilitylab.validation.model_advice import (
        CandidateFormula,
        prepare_model_advice,
        rank_model_candidates,
    )

    try:
        data = load_dataset(dataset)
        required = tuple(item.strip() for item in tags.split(",") if item.strip())
        prepared = prepare_model_advice(data, n_train, tags=required)
        entries = match_catalog(
            "grouped" if isinstance(data, GroupedData) else "event",
            trend.upper() if trend else prepared.assessment.trend,
            required,
        )[:5]
        assessment, results = rank_model_candidates(
            prepared, [CandidateFormula(entry.key, entry.expression) for entry in entries]
        )
    except (ValueError, LookupError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    output = {
        "assessment": asdict(assessment),
        "candidates": [
            {
                **asdict(item),
                "entry": asdict(next(entry for entry in entries if entry.key == item.key)),
            }
            for item in sorted(results, key=lambda result: (result.rank is None, result.rank or 0))
        ],
    }
    typer.echo(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False))


@app.command("recommend")
def recommend_models(
    dataset: str,
    n: Annotated[int | None, typer.Option("--n", help="只用前 N 个观测（模拟训练段）")] = None,
    out: Annotated[Path | None, typer.Option("--out", help="输出目录（CSV）")] = None,
) -> None:
    """Explain which models the data supports, step by step (H2)."""
    from reliabilitylab.validation.recommend import recommend, training_slice

    data = load_dataset(dataset)
    if n is None:
        advice = recommend(data, scope="full_data")
    else:
        try:
            advice = recommend(training_slice(data, n), scope="training_segment")
        except ValueError as exc:
            raise typer.BadParameter(str(exc)) from exc

    scope = "训练段" if advice.scope == "training_segment" else "全部数据（探索性）"
    typer.echo(f"数据集: {dataset}；范围: {scope}；观测数: {advice.n_used}")
    for step in advice.evidence:
        typer.echo(f"{step.step} · {step.title}")
        typer.echo(f"    发现: {step.finding}")
        typer.echo(f"    结论: {step.conclusion}")
    labels = {"high": "高", "medium": "中", "low": "低", "none": "无"}
    typer.echo(f"置信度: {labels[advice.confidence]}")
    typer.echo("推荐:")
    for item in advice.recommended:
        typer.echo(
            f"    {item.model}（{'首选' if item.role == 'primary' else '备选'}）："
            + "；".join(item.reasons)
        )
    if advice.not_recommended:
        typer.echo("不推荐:")
        for item in advice.not_recommended:
            typer.echo(f"    {item.model}：" + "；".join(item.reasons))
    if advice.aic:
        typer.echo("AIC（同族似然模型，辅助证据）:")
        for row in advice.aic:
            aic = "" if row.aic is None else f"{row.aic:.4f}"
            typer.echo(f"    {row.model},{row.status},{aic}")
    for note in advice.notes:
        typer.echo(f"注: {note}")

    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        target = out / "recommendation.csv"
        with target.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["model", "role", "reasons"])
            for item in advice.recommended:
                writer.writerow([item.model, item.role, "；".join(item.reasons)])
            for item in advice.not_recommended:
                writer.writerow([item.model, "rejected", "；".join(item.reasons)])
        typer.echo(f"表: {target}")


@app.command("survey")
def survey(
    out: Annotated[Path, typer.Option(envvar="RLAB_SURVEY_DIR")] = Path("reports/survey"),
) -> None:
    """保存全体内置事件数据集的滚动评测对照。"""
    from reliabilitylab.report.survey import write_survey

    csv_path, html_path = write_survey(out)
    typer.echo(f"CSV: {csv_path}")
    typer.echo(f"HTML: {html_path}")


@app.command("diagnose")
def diagnose(
    dataset: str,
    start: Annotated[int | None, typer.Option("--start", help="滚动起点 n₀")] = None,
    models: Annotated[str | None, typer.Option("--models", help="模型，逗号分隔")] = None,
    ref: Annotated[str, typer.Option("--ref", help="PLR 参考模型")] = "GO",
    out: Annotated[Path | None, typer.Option("--out", help="输出目录（图）")] = None,
) -> None:
    """H3 prequential diagnostics: u-plot, y-plot and sequential likelihood ratio."""
    from reliabilitylab.experiment import ExperimentSpec, model_registry, run_experiment
    from reliabilitylab.validation.prequential import plr, prequential_table, u_plot, y_plot
    from reliabilitylab.validation.rolling import RollingSpec
    from reliabilitylab.viz.prequential_plots import plot_plr, plot_u_values, plot_y_plot

    registry = model_registry()
    names = [name.strip().lower() for name in models.split(",")] if models else list(registry)
    unknown = [name for name in names if name not in registry]
    if unknown:
        raise typer.BadParameter(f"未知模型：{'、'.join(unknown)}")
    reference = ref.strip().upper()
    if reference.lower() not in names:
        raise typer.BadParameter(f"参考模型 {ref} 不在 --models 中")

    data = load_dataset(dataset)
    n0 = start if start is not None else max(math.ceil(data.n / 2), 20)
    experiment = run_experiment(
        ExperimentSpec(dataset, tuple(names), "rolling", rolling=RollingSpec(n0)),
        record_logpdf=True,
        record_prequential=True,
    )
    results = {name.upper(): result for name, result in experiment.results.items()}
    rows, matrix = prequential_table(results)

    typer.echo(f"数据集: {dataset}；起点 n₀ = {n0}；参考模型 {reference}")
    typer.echo("model,n,loglik,loglik_steps,u_D,u_direction,y_D")
    for row in rows:
        loglik = "" if row.log_likelihood is None else f"{row.log_likelihood:.4f}"
        typer.echo(
            f"{row.model},{row.n},{loglik},{row.log_lik_steps},"
            f"{'' if row.u_d is None else f'{row.u_d:.4f}'},{row.u_direction or ''},"
            f"{'' if row.y_d is None else f'{row.y_d:.4f}'}"
        )
    typer.echo("PLR 终值（正表示行模型更好）")
    typer.echo("model,vs,plr_final")
    for (left, right), value in sorted(matrix.items()):
        if right == reference:
            typer.echo(f"{left},{right},{value:.4f}")

    if out is not None:
        curves = []
        for name, result in results.items():
            if name == reference:
                continue
            right = [point.logpdf for point in results[reference].points]
            usable = [
                (index, a, b)
                for index, a, b in zip(
                    [point.index for point in result.points],
                    [point.logpdf for point in result.points],
                    right,
                    strict=True,
                )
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
        if curves:
            typer.echo(f"图: {plot_plr(curves, out, reference)}")
        for name, result in results.items():
            values = [point.u for point in result.points if point.u is not None]
            if len(values) < 3:
                continue
            typer.echo(f"图: {plot_u_values(values, u_plot(values), out, name)}")
            try:
                typer.echo(f"图: {plot_y_plot(y_plot(values), out, name)}")
            except ValueError:
                continue


@app.command("simulate")
def simulate_command(
    model: Annotated[str, typer.Option(help="go、mo、delayed_s")],
    params: Annotated[str, typer.Option(help="格式 a=100,b=0.01")],
    horizon: Annotated[float, typer.Option()],
    reps: Annotated[int, typer.Option(min=1)] = 200,
    seed: Annotated[int, typer.Option(min=0)] = 0,
) -> None:
    """对有真值的模拟数据估计参数和两种区间覆盖率（JSON）。"""
    import json
    from dataclasses import asdict

    from reliabilitylab.validation.simulation import simulate

    try:
        truth = {}
        for item in params.split(","):
            name, value = item.split("=", maxsplit=1)
            name = name.strip()
            if name in truth:
                raise ValueError(f"重复参数：{name}")
            truth[name] = float(value)
        report = simulate(model, truth, horizon, reps, seed)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(json.dumps(asdict(report), ensure_ascii=False, indent=2, allow_nan=False))


@app.command("profile")
def profile_likelihood(
    dataset: str,
    model: Annotated[str, typer.Option("--model", help="go 或 jm")] = "go",
    n: Annotated[int | None, typer.Option("--n", help="只用前 N 个观测")] = None,
    out: Annotated[Path | None, typer.Option("--out", help="输出目录（图）")] = None,
) -> None:
    """Likelihood surface and profile-likelihood intervals for GO or JM."""
    from reliabilitylab.data.contracts import EventData
    from reliabilitylab.validation.profile import go_profile, jm_profile
    from reliabilitylab.viz.profile_plots import plot_profile, plot_surface

    data = load_dataset(dataset)
    if not isinstance(data, EventData):
        raise typer.BadParameter("分组数据不做间隔似然剖面")
    key = model.strip().lower()
    profiles = []
    if key == "go":
        try:
            a, b, surface = go_profile(data, n)
        except ValueError as exc:
            raise typer.BadParameter(str(exc)) from exc
        profiles = [a, b]
        typer.echo(f"GO：a={a.mle}，b={b.mle}；ℓ_max={a.loglik_max:.6f}")
        if out is not None:
            if surface.a_values:
                typer.echo(f"图: {plot_surface(surface, out)}")
            else:
                typer.echo(f"曲面未绘制：{surface.note or '无可用网格'}")
            for item in (a, b):
                typer.echo(f"图: {plot_profile(item, out)}")
    elif key == "jm":
        profile = jm_profile(data, n)
        profiles = [profile]
        typer.echo(f"JM：N₀={profile.mle}；ℓ_max={profile.loglik_max:.6f}")
        if out is not None:
            typer.echo(f"图: {plot_profile(profile, out)}")
    else:
        raise typer.BadParameter("--model 只支持 go 或 jm")

    typer.echo("parameter,mle,profile_lower,profile_upper,profile_note,wald_lower,wald_upper")
    for item in profiles:
        typer.echo(
            f"{item.parameter},{item.mle},"
            f"{'' if item.interval.lower is None else f'{item.interval.lower:.6f}'},"
            f"{'' if item.interval.upper is None else f'{item.interval.upper:.6f}'},"
            f"{item.interval.note},"
            f"{'' if item.wald_lower is None else f'{item.wald_lower:.6f}'},"
            f"{'' if item.wald_upper is None else f'{item.wald_upper:.6f}'}"
        )
    for item in profiles:
        for note in item.notes:
            typer.echo(f"注（{item.parameter}）: {note}")


@app.command("conclude")
def conclude(
    dataset: str,
    model: Annotated[str, typer.Option("--model", help="go、mo、jm 或 iss")] = "go",
    mission: Annotated[
        float, typer.Option("--mission", help="任务时长 Δ，与数据同单位（通常取中位间隔）")
    ] = ...,
    target_reliability: Annotated[
        float | None, typer.Option("--target-reliability", help="目标可靠度 R*；0 表示不给")
    ] = 0.9,
    target_intensity: Annotated[
        float | None, typer.Option("--target-intensity", help="目标强度 λ*；默认不给")
    ] = None,
    bootstrap: Annotated[int, typer.Option("--bootstrap", help="bootstrap 次数（≤ 1000）")] = 200,
    seed: Annotated[int, typer.Option("--seed", help="bootstrap 随机种子")] = 0,
    out: Annotated[Path | None, typer.Option("--out", help="输出目录（CSV）")] = None,
) -> None:
    """H4 conclusion card: remaining faults, intensity, R(Δ|T) and the wait for a target."""
    from reliabilitylab.decision.conclusion import conclusion_card

    data = load_dataset(dataset)
    target = None if target_reliability == 0 else target_reliability
    try:
        card = conclusion_card(
            data,
            model,
            mission=mission,
            dataset=dataset,
            target_reliability=target,
            target_intensity=target_intensity,
            bootstrap=bootstrap,
            seed=seed,
        )
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc

    typer.echo(
        f"数据集: {card.dataset}；模型: {card.model}；n = {card.n}；"
        f"T = {card.end_time:g}{data.unit if hasattr(data, 'unit') else ''}；"
        f"删失: {'是' if card.censored else '否'}"
    )
    typer.echo(
        f"任务时长 Δ = {card.mission:g}；目标可靠度 "
        f"{'—' if card.target_reliability is None else card.target_reliability}；目标强度 "
        f"{'—' if card.target_intensity is None else card.target_intensity}；"
        f"bootstrap B = {card.bootstrap_b}，失败 {card.bootstrap_failed}，种子 {card.seed}"
    )
    typer.echo("quantity,label,value,delta_low,delta_high,bootstrap_low,bootstrap_high,note")

    def form(value):
        return "" if value is None else f"{value:.6g}"

    for item in card.quantities:
        delta = item.delta or (None, None)
        boot = item.bootstrap or (None, None)
        typer.echo(
            f"{item.key},{item.label},{form(item.value)},{form(delta[0])},{form(delta[1])},"
            f"{form(boot[0])},{form(boot[1])},{item.note}"
        )
    for assumption in card.assumptions:
        typer.echo(f"假设: {assumption}")
    for warning in card.warnings:
        typer.echo(f"注: {warning}")

    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        target_path = out / "conclusion.csv"
        with target_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(
                [
                    "quantity",
                    "label",
                    "unit",
                    "value",
                    "delta_low",
                    "delta_high",
                    "bootstrap_low",
                    "bootstrap_high",
                    "note",
                ]
            )
            for item in card.quantities:
                delta = item.delta or (None, None)
                boot = item.bootstrap or (None, None)
                writer.writerow(
                    [
                        item.key,
                        item.label,
                        item.unit,
                        item.value,
                        delta[0],
                        delta[1],
                        boot[0],
                        boot[1],
                        item.note,
                    ]
                )
        typer.echo(f"表: {target_path}")


plugin_app = typer.Typer(help="本机 Python 插件模型")
app.add_typer(plugin_app, name="plugin")


@plugin_app.command("check")
def plugin_check(path: Path) -> None:
    """对插件文件逐项做准入测试（会执行该文件的代码，只用于你信任的本机文件）。"""
    from reliabilitylab.extensions import load_plugin_file

    if not path.is_file():
        raise typer.BadParameter(f"没有找到文件：{path}")
    admitted = True
    for item in load_plugin_file(path, register=False):
        admitted &= item.admitted
        typer.echo(f"{item.key or path.name}：{'通过' if item.admitted else '未通过'} {item.error}")
        for check in item.report.checks if item.report else ():
            mark = "跳过" if check.skipped else "通过" if check.passed else "失败"
            typer.echo(f"  [{mark}] {check.title}{'：' + check.detail if check.detail else ''}")
    if not admitted:
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
