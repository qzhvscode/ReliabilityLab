"""Courseware P61 diagnostics: accuracy bars and residual distributions."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.figure import Figure
from scipy.stats import norm, probplot

from reliabilitylab.validation.metrics import MetricSet
from reliabilitylab.validation.residuals import (
    EvaluationResult,
    ResidualTest,
    residual_series,
    residual_tests,
)
from reliabilitylab.viz.eda_plots import _font

METRICS = ("mae", "ae", "mspe", "rmse", "r2")
LABELS = {
    "mae": "MAE",
    "ae": "AE",
    "mspe": "MSPE",
    "rmse": "RMSE",
    "r2": "R²",
}


def _ordered(items: Mapping[str, object], order: Sequence[str] | None) -> list[str]:
    names = list(order) if order is not None else []
    names.extend(name for name in items if name not in names)
    return names


def accuracy_values(
    metrics: Mapping[str, MetricSet], order: Sequence[str] | None = None
) -> tuple[list[str], dict[str, dict[str, float | None]]]:
    """Return the model order and the five metric values drawn in the bars."""
    names = _ordered(metrics, order)
    values = {
        name: {metric: getattr(metrics[name], metric) for metric in METRICS} for name in names
    }
    return names, values


def _fmt(value: float) -> str:
    """Readable bar labels: no scientific notation for ordinary magnitudes."""
    if abs(value) >= 1000:
        return f"{value:.0f}"
    if abs(value) >= 10:
        return f"{value:.1f}"
    if abs(value) >= 1:
        return f"{value:.2f}"
    return f"{value:.3f}"


def build_accuracy_figure(
    metrics: Mapping[str, MetricSet], order: Sequence[str] | None = None
) -> tuple[Figure, dict[str, dict[str, float | None]]]:
    """Build five metric subplots; R² may be negative and the axis is not clipped."""
    _font()
    names, values = accuracy_values(metrics, order)
    fig, axes = plt.subplots(1, 5, figsize=(22, 5.8), constrained_layout=True)
    x = np.arange(len(names))
    colors = ["#dd8452" if name.startswith("ENS-") else "#4c72b0" for name in names]
    for ax, metric in zip(axes, METRICS, strict=True):
        heights = [0.0 if values[name][metric] is None else values[name][metric] for name in names]
        ax.bar(x, heights, color=colors)
        ax.axhline(0.0, color="gray", linewidth=0.8)
        for index, name in enumerate(names):
            value = values[name][metric]
            if value is None:
                ax.text(index, 0.0, "无", ha="center", va="bottom", fontsize=8, rotation=90)
            else:
                ax.text(
                    index,
                    value,
                    _fmt(value),
                    ha="center",
                    va="bottom" if value >= 0 else "top",
                    fontsize=7,
                    rotation=90,
                )
        ax.set_title(LABELS[metric])
        ax.set_xticks(x)
        ax.set_xticklabels(names, rotation=60, ha="right", fontsize=8)
        ax.grid(axis="y", alpha=0.3)
    fig.suptitle("多模型精度对比（严格层 MAE 排名；缺失值标“无”，R² 可为负）")
    return fig, values


def plot_accuracy_bars(
    metrics: Mapping[str, MetricSet],
    out: Path,
    order: Sequence[str] | None = None,
    filename: str = "accuracy_bars.png",
) -> Path:
    """Save the five-panel accuracy bar chart."""
    fig, _ = build_accuracy_figure(metrics, order)
    out.mkdir(parents=True, exist_ok=True)
    path = out / filename
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def _p_label(value: float | None) -> str:
    return "无" if value is None else f"{value:.3g}"


def build_residual_figure(
    results: Mapping[str, EvaluationResult], order: Sequence[str] | None = None
) -> tuple[Figure, dict[str, ResidualTest]]:
    """Build one histogram + Q–Q subplot per model; short results are annotated."""
    _font()
    names = _ordered(results, order)
    tests = residual_tests(results, names)
    columns = 3
    rows = max(1, math.ceil(len(names) / columns))
    fig, axes = plt.subplots(
        rows, columns, figsize=(15, 3.4 * rows), squeeze=False, constrained_layout=True
    )
    for ax, name in zip(axes.flat, names, strict=False):
        values = np.asarray(residual_series(results[name]), dtype=float)
        test = tests[name]
        if values.size == 0:
            ax.text(0.5, 0.5, "无有效残差", ha="center", va="center", transform=ax.transAxes)
            ax.set_axis_off()
            continue
        ax.hist(
            values,
            bins=min(10, max(3, values.size // 2)),
            density=True,
            alpha=0.65,
            color="#4c72b0",
        )
        if values.size >= 2 and np.std(values, ddof=1) > 0:
            xs = np.linspace(float(values.min()), float(values.max()), 200)
            ax.plot(xs, norm.pdf(xs, np.mean(values), np.std(values, ddof=1)), color="#c44e52")
        ax.set_title(f"{name}  Ljung–Box p={_p_label(test.ljung_box_p)}")
        ax.set_xlabel("残差")
        ax.set_ylabel("密度")
        if test.note:
            ax.text(0.02, 0.95, test.note, transform=ax.transAxes, fontsize=7, va="top")
        if values.size >= 3 and np.std(values, ddof=1) > 0:
            inset = ax.inset_axes([0.62, 0.55, 0.34, 0.38])
            probplot(values, dist="norm", plot=inset)
            inset.set_title("Q–Q", fontsize=8)
            inset.set_xlabel("理论分位数", fontsize=7)
            inset.set_ylabel("样本分位数", fontsize=7)
            inset.tick_params(labelsize=6)
    for ax in list(axes.flat)[len(names) :]:
        ax.set_axis_off()
    fig.suptitle("残差分布与正态 Q–Q 图（Ljung–Box 滞后 min(10, n/5)）")
    return fig, tests


def plot_residual_distributions(
    results: Mapping[str, EvaluationResult],
    out: Path,
    order: Sequence[str] | None = None,
    filename: str = "residual_distributions.png",
) -> Path:
    """Save the residual histogram and Q–Q panel."""
    fig, _ = build_residual_figure(results, order)
    out.mkdir(parents=True, exist_ok=True)
    path = out / filename
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path
