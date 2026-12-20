"""Error profile behind the result analysis in docs/course (run from repository root).

Reads the sys1 rolling replay written by generate-submission-evidence.py and prints,
for every model, where its error comes from. Also reports the hyperparameters chosen on
the first 68 intervals and how far BP's last forecast depends on the initial weights.
Output: artifacts/submission/evidence/analysis.txt
"""

import json
from pathlib import Path

import numpy as np
from scipy.stats import kstest

from reliabilitylab.data.contracts import from_failure_times
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.models.arima import ARIMA
from reliabilitylab.models.bp import BP
from reliabilitylab.models.go import GO
from reliabilitylab.models.jm import JM
from reliabilitylab.models.mo import MO
from reliabilitylab.models.svr import SVR
from reliabilitylab.solvers.mle import default_fit_config
from reliabilitylab.solvers.tuning import BP_GRID, SVR_SPACE, TimeSeriesTuner

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "artifacts/submission/evidence"
START = 68


def error_profile(replay):
    for name, record in replay.items():
        rows = record["predictions"]
        index = sorted(rows, key=int)
        actual = np.array([rows[i]["actual"] for i in index], float)
        point = np.array([rows[i]["point"] for i in index], float)
        error = actual - point
        size = np.abs(error)
        worst = np.argsort(-size)[:5]
        squares = np.sort(error**2)
        yield f"{name}: MAE={size.mean():.2f} median_abs={np.median(size):.1f}"
        yield f"  bias(actual-pred)={error.mean():.1f} overestimated={(point > actual).sum()}/68"
        yield f"  range={point.min():.0f}..{point.max():.0f} negative={(point < 0).sum()}"
        yield f"  top3 share of SSE={squares[-3:].sum() / squares.sum():.3f}"
        yield f"  MAE first half={size[:34].mean():.1f} second half={size[34:].mean():.1f}"
        yield f"  MAE without last point={size[:-1].mean():.1f}"
        yield "  worst: " + "; ".join(
            f"#{index[j]} actual={actual[j]:.0f} pred={point[j]:.0f}" for j in worst
        )
        u = [rows[i]["u"] for i in index if rows[i].get("u") is not None]
        if u:
            test = kstest(u, "uniform")
            yield f"  u-plot D={test.statistic:.4f} p={test.pvalue:.4f}"
        if rows[index[-1]].get("weights"):
            for i in ("74", "95", "136"):
                weights = rows[i]["weights"]
                yield f"  weights #{i}: " + ", ".join(
                    f"{k}={v:.3f}" for k, v in weights.items()
                )


def plot_key_forecasts(replay):
    """Four representative models; BP's outliers would flatten every other curve."""
    import matplotlib.pyplot as plt

    from reliabilitylab.viz.eda_plots import _font

    _font()
    figure, axis = plt.subplots(figsize=(8, 3.8), constrained_layout=True)
    index = sorted(replay["MO"]["predictions"], key=int)
    x = [int(i) for i in index]
    actual = [replay["MO"]["predictions"][i]["actual"] for i in index]
    axis.plot(x, actual, color="#999999", lw=1.2, marker="o", ms=3, label="实测")
    styles = {"MO": "#c0392b", "GO": "#2e6da4", "ARIMA": "#2f8f5b", "SVR": "#c98a1b"}
    for name, color in styles.items():
        rows = replay[name]["predictions"]
        axis.plot(x, [rows[i]["point"] for i in index], color=color, lw=1.8, label=name)
    axis.set(xlabel="失效序号", ylabel="失效间隔（CPU 秒）")
    axis.legend(ncols=5, frameon=False, loc="upper left")
    axis.grid(alpha=0.2)
    axis.spines[["top", "right"]].set_visible(False)
    figure.savefig(EVIDENCE / "sys1/figures/key_forecasts.png", dpi=220)
    plt.close(figure)


def fitted_settings():
    data = load_dataset("sys1")
    config = default_fit_config(0)
    initial = from_failure_times(data.times[:START], unit=data.unit)
    before_last = from_failure_times(data.times[:-1], unit=data.unit)
    tuner = TimeSeriesTuner()
    bp = tuner.grid(BP, BP_GRID, initial, config)
    svr = tuner.swarm(SVR, SVR_SPACE, initial, config)
    yield f"split fit={bp.n_fit} validation={bp.n_validation}"
    yield f"BP best={bp.best} fitness={bp.fitness:.4f} trials={len(bp.trials)}"
    yield f"SVR best={svr.best} fitness={svr.fitness:.4f} trials={len(svr.trials)}"
    order = ARIMA().fit(initial, config).params
    yield "ARIMA order=" + str(tuple(int(order[k]) for k in "pdq"))
    for cls in (JM, GO, MO):
        for label, part in (("first 68", initial), ("first 135", before_last)):
            fit = cls().fit(part, config)
            yield f"{cls.name} {label}: {fit.status} {fit.params}"
    yield f"BP inputs for #136: {list(map(float, data.intervals[-1 - bp.best['d'] : -1]))}"
    for seed in range(10):
        model = BP(**bp.best, seed=seed)
        status = model.fit(before_last, config).status
        yield f"BP #136 seed={seed} {status} pred={model.predict_next(before_last).point}"


if __name__ == "__main__":
    replay = json.loads(
        (EVIDENCE / "sys1/replay/expected.json").read_text(encoding="utf-8")
    )[1]
    plot_key_forecasts(replay)
    lines = [*error_profile(replay), *fitted_settings()]
    (EVIDENCE / "analysis.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
