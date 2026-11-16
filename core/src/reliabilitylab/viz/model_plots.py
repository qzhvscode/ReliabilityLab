"""Plots of fitted cumulative failures and holdout interval forecasts."""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import MaxNLocator
from scipy.integrate import solve_ivp

from reliabilitylab.data.contracts import EventData
from reliabilitylab.models.base import FitStatus, PredStatus
from reliabilitylab.validation.holdout import HoldoutResult, HoldoutSpec
from reliabilitylab.viz.eda_plots import _font

BASIS_LABEL = {
    "conditional_median": "条件中位数",
    "expected_path": "期望路径",
    "regression_point": "回归点预测",
    "recursive_point": "递推点预测",
    "ensemble": "组合预测",
}


def plot_board(
    data: EventData, spec: HoldoutSpec, models: dict, results: dict[str, HoldoutResult], out: Path
) -> list[Path]:
    """Save cumulative curves and exactly the forecast points used for metrics."""
    _font()
    out.mkdir(parents=True, exist_ok=True)
    times = np.linspace(0, float(data.times[spec.n_train + spec.n_test - 1]), 300)
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.step(
        np.r_[0, data.times[: spec.n_train + spec.n_test]],
        np.arange(spec.n_train + spec.n_test + 1),
        where="post",
        label="实测",
    )
    ax.axvline(data.times[spec.n_train - 1], color="gray", linestyle=":", label="训练/测试分界")
    skipped = []
    for name, model in models.items():
        if results[name].fit.status is not FitStatus.OK:
            continue
        if name == "JM":
            # Pure-birth state probabilities; real N0 admits only positive rates.
            p = results[name].fit.params
            rates = p["phi"] * np.maximum(p["N0"] - np.arange(int(np.ceil(p["N0"]))), 0)

            def rhs(t, state, rates=rates):
                flows = rates * state[:-1]
                return np.r_[-flows[0], flows[:-1] - flows[1:], flows[-1]]

            init = np.zeros(len(rates) + 1)
            init[0] = 1
            state = solve_ivp(rhs, (0, times[-1]), init, t_eval=times, rtol=1e-7, atol=1e-9).y
            curve = np.arange(len(init)) @ state
        elif hasattr(model, "mean_value"):
            curve = [model.mean_value(float(t)) for t in times]
        else:  # data-driven models predict intervals only; no mean value function
            skipped.append(name)
            continue
        rmse = results[name].metrics.rmse
        suffix = f" RMSE={rmse:.4g}" if rmse is not None else " RMSE=无"
        ax.plot(times, curve, "--", label=f"{name}{suffix}")
    ax.set(xlabel="时间 / " + data.unit, ylabel="累计失效数")
    ax.legend()
    fig.tight_layout()
    if skipped:
        fig.subplots_adjust(bottom=0.18)
        fig.text(
            0.5,
            0.01,
            "未画均值曲线（无均值函数）：" + "、".join(skipped),
            ha="center",
            va="bottom",
            fontsize=8,
        )
    cumulative = out / "cumulative.png"
    fig.savefig(cumulative, dpi=150)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(9, 5))
    points = next(iter(results.values())).points
    ax.plot([p.index for p in points], [p.actual for p in points], "-o", label="实测")
    for name, result in results.items():
        basis = BASIS_LABEL.get(result.points[0].forecast.basis, result.points[0].forecast.basis)
        rmse = f"{result.metrics.rmse:.4g}" if result.metrics.rmse is not None else "无"
        ax.plot(
            [p.index for p in result.points],
            [p.predicted if p.predicted is not None else np.nan for p in result.points],
            "--o",
            label=f"{name}（{basis}）RMSE={rmse}",
        )
    top = ax.get_ylim()[1]
    for result in results.values():
        missing = [
            p.index for p in result.points if p.forecast.status is PredStatus.NO_FINITE_MEDIAN
        ]
        if missing:
            ax.scatter(
                missing,
                [top] * len(missing),
                facecolors="none",
                edgecolors="black",
                marker="o",
                clip_on=False,
            )
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.set(
        xlabel="失效序号",
        ylabel="失效间隔 / " + data.unit,
        title="预测口径见图例；空心标记：NO_FINITE_MEDIAN",
    )
    ax.legend()
    fig.tight_layout()
    forecast = out / "intervals.png"
    fig.savefig(forecast, dpi=150)
    plt.close(fig)
    return [cumulative, forecast]


def plot_rolling(results: dict, out: Path) -> list[Path]:
    """Write rolling predictions and cumulative absolute errors over common points."""
    from reliabilitylab.validation.rolling import compare_rolling

    _font()
    out.mkdir(parents=True, exist_ok=True)
    board = compare_rolling(results)
    fig, ax = plt.subplots(figsize=(9, 5))
    first = next(iter(results.values()))
    ax.plot([p.index for p in first.points], [p.actual for p in first.points], label="实测")
    for name, result in results.items():
        ax.plot(
            [p.index for p in result.points],
            [
                p.forecast.point if p.forecast.status is PredStatus.OK else np.nan
                for p in result.points
            ],
            "--",
            label=name
            + (
                f" RMSE={result.metrics.rmse:.4g}"
                if result.metrics.rmse is not None
                else " RMSE=无"
            ),
        )
    ax.set(xlabel="失效序号", ylabel="失效间隔", title="滚动一步预测")
    ax.legend()
    fig.tight_layout()
    forecast = out / "rolling_forecasts.png"
    fig.savefig(forecast, dpi=150)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(9, 5))
    for name, result in results.items():
        points = {p.index: p for p in result.points}
        errors = [abs(points[i].actual - points[i].forecast.point) for i in board.indices]
        common = board.common.get(name)
        suffix = f" RMSE={common.rmse:.4g}" if common and common.rmse is not None else ""
        ax.plot(board.indices, np.cumsum(errors), "--", label=f"{name}{suffix}")
    ax.set(xlabel="失效序号", ylabel="累计绝对误差", title="共同评分点的累计绝对误差")
    ax.legend()
    fig.tight_layout()
    errors = out / "rolling_absolute_errors.png"
    fig.savefig(errors, dpi=150)
    plt.close(fig)

    from reliabilitylab.viz.diagnostics import plot_accuracy_bars, plot_residual_distributions

    order = sorted(
        results,
        key=lambda name: (
            board.ranks.get(name) is None,
            board.ranks.get(name) or 10**6,
            name,
        ),
    )
    bars = plot_accuracy_bars(board.common, out, order=order)
    residuals = plot_residual_distributions(results, out, order=order)
    return [forecast, errors, bars, residuals]
