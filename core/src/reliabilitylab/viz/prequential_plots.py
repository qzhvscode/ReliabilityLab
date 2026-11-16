"""Plots for the prequential diagnostics: u-plot, y-plot and PLR curves."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from reliabilitylab.validation.prequential import PLR, UPlot, YPlot
from reliabilitylab.viz.eda_plots import _font


def plot_u_values(values: list[float], result: UPlot, out: Path, name: str) -> Path:
    """u-plot with the actual step curve, annotated with D, p and direction."""
    _font()
    out.mkdir(parents=True, exist_ok=True)
    ordered = np.sort(np.asarray([v for v in values if np.isfinite(v)], dtype=float))
    n = len(ordered)
    fig, ax = plt.subplots(figsize=(6.2, 5))
    ax.step(
        np.r_[0.0, ordered],
        np.r_[0.0, np.arange(1, n + 1) / n],
        where="post",
        label="经验分布",
    )
    ax.plot([0, 1], [0, 1], color="gray", linestyle="--", label="均匀分布（理想）")
    ax.set(
        xlim=(0, 1),
        ylim=(0, 1),
        xlabel="u = F(x)",
        ylabel="累计频率",
        title=f"u-plot · {name} · {result.direction}",
    )
    ax.text(
        0.03,
        0.95,
        f"D={result.d:.3f}\np={result.p_value:.3g}\nn={result.n}"
        + (f"\n排除 {result.excluded} 点" if result.excluded else ""),
        transform=ax.transAxes,
        va="top",
        fontsize=9,
        bbox={"facecolor": "white", "edgecolor": "#d9e2ec", "alpha": 0.9},
    )
    ax.legend(loc="lower right", fontsize=9)
    fig.tight_layout()
    path = out / f"uplot_{name.lower()}.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_y_plot(result: YPlot, out: Path, name: str) -> Path:
    """Cumulative shares against the uniform reference."""
    _font()
    out.mkdir(parents=True, exist_ok=True)
    if not result.points:
        raise ValueError("y-plot has no points to draw")
    indices = np.asarray([point[0] for point in result.points], dtype=float)
    shares = np.asarray([point[1] for point in result.points], dtype=float)
    reference = indices / (len(shares) + 1)
    fig, ax = plt.subplots(figsize=(7.0, 4.8))
    ax.plot(indices, shares, "-o", markersize=3, label="y 累计份额")
    ax.plot(indices, reference, color="gray", linestyle="--", label="均匀参考")
    ax.set(
        xlabel="失效序号",
        ylabel="y = Σx / Σx_total",
        title=f"y-plot · {name} · D={result.d:.3f}",
    )
    ax.text(
        0.03,
        0.05,
        f"D={result.d:.3f}\np={result.p_value:.3g}\nm={result.n}"
        + (f"\n排除 {result.excluded} 点" if result.excluded else ""),
        transform=ax.transAxes,
        fontsize=9,
        bbox={"facecolor": "white", "edgecolor": "#d9e2ec", "alpha": 0.9},
    )
    ax.legend(loc="upper left", fontsize=9)
    fig.tight_layout()
    path = out / f"yplot_{name.lower()}.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_plr(curves: list[PLR], out: Path, reference: str) -> Path:
    """Cumulative log ratio of each model against the reference."""
    _font()
    out.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7.4, 4.8))
    ax.axhline(0.0, color="gray", linestyle="--", linewidth=1, label="无差别")
    for curve in curves:
        ax.plot(curve.steps, curve.cumulative, label=f"{curve.first} vs {reference}")
    ax.set(
        xlabel="失效序号",
        ylabel=f"Σ log f(model) − log f({reference})",
        title=f"序贯似然比（参考 {reference}）",
    )
    ax.legend(loc="best", fontsize=8)
    fig.tight_layout()
    path = out / "plr.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path
