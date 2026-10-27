"""命令行入口：`rlab`。各子命令随任务卡逐步加入（如 `rlab data inspect`）。"""

import csv
import math
from pathlib import Path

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


if __name__ == "__main__":
    app()
