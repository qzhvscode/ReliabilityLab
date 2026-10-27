"""Static, noninteractive EDA plots for event and grouped observations."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager

from reliabilitylab.data.contracts import EventData, GroupedData
from reliabilitylab.data.eda import EdaReport
from reliabilitylab.data.trend import TrendKind


def _font() -> None:
    """Select the first available CJK font; otherwise fail clearly."""
    fonts = {f.name for f in font_manager.fontManager.ttflist}
    for name in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Noto Sans CJK JP"):
        if name in fonts:
            plt.rcParams["font.sans-serif"] = [name]
            plt.rcParams["axes.unicode_minus"] = False
            return
    raise RuntimeError("缺少中文字体：请安装 Microsoft YaHei、SimHei 或 Noto Sans CJK")


def plot_eda(data: EventData | GroupedData, report: EdaReport, out: str | Path) -> list[Path]:
    """Write four plots, preserving grouped/event distinction and zero positions."""
    _font()
    root = Path(out)
    root.mkdir(parents=True, exist_ok=True)
    paths = []

    def save(name: str) -> None:
        path = root / name
        plt.tight_layout()
        plt.savefig(path, dpi=150)
        plt.close()
        paths.append(path)

    plt.figure(figsize=(8, 4))
    if isinstance(data, EventData):
        plt.step(np.r_[0, data.times], np.arange(data.n + 1), where="post")
        plt.axvline(data.end_time, color="gray", linestyle=":", label="观测截止")
        plt.legend()
    else:
        plt.step(data.edges, np.r_[0, np.cumsum(data.counts)], where="post")
    plt.xlabel("时间 / " + data.unit)
    plt.ylabel("累计失效数")
    save("01_cumulative.png")

    plt.figure(figsize=(8, 4))
    if isinstance(data, EventData):
        plt.plot(np.arange(1, data.n + 1), data.intervals, lw=1)
        if report.zero_indices:
            plt.scatter(
                report.zero_indices,
                np.zeros(len(report.zero_indices)),
                c="red",
                s=20,
                label="零间隔",
            )
            plt.legend()
        plt.ylabel("失效间隔 / " + data.unit)
        plt.xlabel("失效序号")
    else:
        plt.bar(np.arange(1, len(data.counts) + 1), data.counts)
        plt.xlabel("分组序号")
        plt.ylabel("分组失效数")
    save("02_observations.png")

    plt.figure(figsize=(8, 4))
    plt.plot(np.arange(2, len(report.laplace) + 2), report.laplace)
    z = report.verdict.threshold
    plt.axhline(z, color="gray", linestyle="--", label=f"+{z:.2f}")
    plt.axhline(-z, color="gray", linestyle="--", label=f"−{z:.2f}")
    if report.verdict.category is TrendKind.S_SHAPED:
        plt.axvline(
            report.verdict.peak_k,
            color="darkorange",
            linestyle=":",
            label=f"峰值 k={report.verdict.peak_k}",
        )
    plt.title(f"{report.name} · {report.verdict.category.value}")
    plt.legend()
    plt.xlabel("失效序号" if isinstance(data, EventData) else "分组序号")
    plt.ylabel("Laplace 因子")
    save("03_laplace.png")

    plt.figure(figsize=(8, 4))
    if report.running_mean is not None:
        plt.plot(np.arange(1, len(report.running_mean) + 1), report.running_mean)
        plt.xlabel("失效序号")
        plt.ylabel("平均失效间隔 / " + data.unit)
    else:
        plt.text(0.5, 0.5, "分组数据不提供原始间隔，无法计算算术平均", ha="center", va="center")
        plt.axis("off")
    save("04_running_mean.png")
    return paths
