"""Generate actual evidence for the submission material (run from repository root)."""

import csv
import json
import math
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts/submission/evidence"


def cli(*args):
    subprocess.run(
        [sys.executable, "-m", "reliabilitylab.cli", *args], cwd=ROOT, check=True
    )


def plot_models(replay):
    target = OUT / "model-plots"
    target.mkdir(parents=True, exist_ok=True)
    groups = {name: [name] for name in replay if not name.startswith("ENS-")}
    groups["ENS"] = [name for name in replay if name.startswith("ENS-")]
    for label, members in groups.items():
        figure, axis = plt.subplots(figsize=(8.6, 3.8), layout="constrained")
        first = replay[members[0]]["predictions"]
        idx = sorted(first, key=int)
        axis.plot(
            list(map(int, idx)),
            [first[i]["actual"] for i in idx],
            color="#313e4c",
            linewidth=1.3,
            label="Observed",
        )
        for member in members:
            rows = replay[member]["predictions"]
            axis.plot(
                list(map(int, idx)),
                [rows[i]["point"] for i in idx],
                linewidth=1.2,
                label=member,
            )
        axis.set(
            xlabel="Failure index",
            ylabel="Interval (CPU time)",
            title=f"sys1 | rolling one-step | {label}",
        )
        axis.legend(loc="upper right", ncol=2)
        axis.grid(alpha=0.2)
        figure.savefig(target / f"{label}.png", dpi=170)
        plt.close(figure)


def write_error_details(replay):
    """Summarise the actual strict common forecast errors for document analysis."""
    points = {name: values["predictions"] for name, values in replay.items()}
    common = set.intersection(
        *(
            {
                index
                for index, row in rows.items()
                if row["status"] == "ok"
                and row["point"] is not None
                and math.isfinite(row["point"])
            }
            for rows in points.values()
        )
    )
    if not common:
        raise ValueError("No strict common prediction points")
    summaries = []
    for name, rows in points.items():
        errors = [
            (int(index), rows[index]["actual"], rows[index]["point"])
            for index in common
        ]
        errors.sort(key=lambda row: abs(row[2] - row[1]), reverse=True)
        squared = [(prediction - actual) ** 2 for _, actual, prediction in errors]
        index, actual, prediction = errors[0]
        negative = sorted(i for i, _, value in errors if value < 0)
        summaries.append(
            {
                "model": name,
                "n_common": len(common),
                "n_boundary": sum(
                    rows[i]["fit_status"] == "at_boundary" for i in common
                ),
                "n_negative": len(negative),
                "negative_indices": ";".join(map(str, negative)),
                "mean_signed_error": sum(value - y for _, y, value in errors)
                / len(errors),
                "largest_error_index": index,
                "largest_error_actual": actual,
                "largest_error_prediction": prediction,
                "largest_abs_error": abs(prediction - actual),
                "largest_squared_error_share": squared[0] / sum(squared)
                if sum(squared)
                else 0.0,
                "top3_squared_error_share": sum(squared[:3]) / sum(squared)
                if sum(squared)
                else 0.0,
            }
        )
    with (OUT / "sys1/model_error_details.csv").open(
        "w", encoding="utf-8", newline=""
    ) as stream:
        writer = csv.DictWriter(stream, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)


def plot_accuracy_for_print():
    """Use the strict-score CSV to draw the same metrics at document width."""
    from matplotlib.patches import Patch
    from matplotlib.ticker import MaxNLocator
    from reliabilitylab.viz.eda_plots import _font

    _font()

    directory = OUT / "sys1"
    with (directory / "metrics_rolling_strict.csv").open(
        encoding="utf-8-sig", newline=""
    ) as stream:
        rows = list(csv.DictReader(stream))
    names = [row["model"] for row in rows]
    metrics = ("MAE", "AE", "MSPE", "RMSE", "R2")
    colors = ["#cc7944" if name.startswith("ENS-") else "#436c9a" for name in names]
    fig, axes = plt.subplots(
        1,
        5,
        figsize=(7.6, 4.5),
        sharey=True,
        constrained_layout=True,
        gridspec_kw={"wspace": 0.045},
    )
    positions = range(len(rows))
    for ax, metric in zip(axes, metrics, strict=True):
        values = [float(row[metric]) if row[metric] else None for row in rows]
        ax.barh(positions, [value or 0 for value in values], color=colors, height=0.65)
        for i, value in enumerate(values):
            if value is None:
                ax.text(0, i, "N/A", va="center", fontsize=8)
        ax.axvline(0.0, color="#666666", lw=0.7)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=3))
        ax.tick_params(axis="x", labelsize=9)
        ax.set_title("R²" if metric == "R2" else metric, fontsize=12, weight="bold")
        ax.grid(axis="x", alpha=0.18)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.set_axisbelow(True)
    axes[0].set_yticks(list(positions), names, fontsize=11)
    axes[0].invert_yaxis()
    fig.legend(
        handles=[
            Patch(color="#436c9a", label="单模型"),
            Patch(color="#cc7944", label="组合模型"),
        ],
        loc="outside lower center",
        ncols=2,
        frameon=False,
        fontsize=10,
    )
    fig.suptitle("sys1 滚动一步预测（严格共同评分点）", fontsize=12)
    fig.savefig(directory / "figures/accuracy_bars_print.png", dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if "--plots-only" not in sys.argv:
        for dataset in ("sys1", "tohma", "ntds"):
            cli("data", "inspect", dataset, "--out", str(OUT / f"{dataset}-eda"))
        cli(
            "run",
            "--dataset",
            "sys1",
            "--models",
            "all",
            "--start",
            "68",
            "--tune",
            "--bundle-ready",
            "--out",
            str(OUT / "sys1"),
        )
    replay = json.loads(
        (OUT / "sys1/replay/expected.json").read_text(encoding="utf-8")
    )[1]
    plot_models(replay)
    write_error_details(replay)
    plot_accuracy_for_print()
