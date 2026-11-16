"""Likelihood-surface and profile-likelihood plots."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from reliabilitylab.validation.profile import CONTOURS, Profile, Surface
from reliabilitylab.viz.eda_plots import _font


def plot_surface(surface: Surface, out: Path) -> Path:
    """GO a–b likelihood surface with the ridge and the MLE."""
    if not surface.a_values or not surface.b_values:
        raise ValueError("surface is empty (no finite MLE)")
    _font()
    out.mkdir(parents=True, exist_ok=True)
    a = np.asarray(surface.a_values)
    b = np.asarray(surface.b_values)
    delta = np.asarray(surface.delta)
    fig, ax = plt.subplots(figsize=(7.0, 5.2))
    mesh = ax.contourf(a, b, delta, levels=20, cmap="viridis", alpha=0.75)
    lines = ax.contour(a, b, delta, levels=list(CONTOURS), colors="white", linewidths=1.2)
    ax.clabel(lines, fmt="%.2f", fontsize=8)
    ridge_a = [pair[1] for pair in surface.ridge]
    ridge_b = [pair[0] for pair in surface.ridge]
    ax.plot(ridge_a, ridge_b, color="#c44e52", linewidth=1.6, label="山脊 â(b)")
    if surface.mle is not None:
        ax.plot(
            surface.mle[0], surface.mle[1], "o", color="white", markeredgecolor="black", label="MLE"
        )
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set(xlabel="a", ylabel="b", title="GO 的 a–b 对数似然曲面（Δℓ）")
    ax.legend(loc="upper right", fontsize=8)
    fig.colorbar(mesh, ax=ax, label="ℓ − ℓ_max")
    fig.tight_layout()
    path = out / "go_surface.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_profile(profile: Profile, out: Path) -> Path:
    """Profile curve with the threshold and the interval endpoints."""
    _font()
    out.mkdir(parents=True, exist_ok=True)
    values = np.asarray(profile.curve.values, dtype=float)
    loglik = np.asarray(profile.curve.loglik, dtype=float)
    threshold = profile.loglik_max - profile.threshold
    fig, ax = plt.subplots(figsize=(7.0, 4.6))
    ax.plot(values, loglik, color="#4c72b0", linewidth=1.8, label="剖面对数似然")
    ax.axhline(
        threshold,
        color="gray",
        linestyle="--",
        linewidth=1,
        label=f"ℓ_max − {profile.threshold:.3f}",
    )
    for endpoint in (profile.interval.lower, profile.interval.upper):
        if endpoint is not None:
            ax.axvline(endpoint, color="#c44e52", linestyle=":", linewidth=1)
    if profile.mle is not None:
        ax.axvline(profile.mle, color="#2a9d8f", linestyle="-", linewidth=1, alpha=0.7)
    if profile.interval.upper is None:
        ax.annotate(
            "上限不存在",
            xy=(0.98, 0.85),
            xycoords="axes fraction",
            ha="right",
            fontsize=9,
            arrowprops=None,
            bbox={"facecolor": "#fff3cd", "edgecolor": "#e0c068"},
        )
    if profile.curve.parameter == "b":
        ax.set_xscale("log")
    ax.set(
        xlabel=profile.curve.parameter,
        ylabel="ℓ_p",
        title=f"{profile.model} 的 {profile.curve.parameter} 剖面似然",
    )
    ax.legend(loc="lower center", fontsize=8)
    fig.tight_layout()
    path = out / f"profile_{profile.model.lower()}_{profile.curve.parameter.lower()}.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path
