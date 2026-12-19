"""Generate actual evidence for the submission material (run from repository root)."""

import json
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


def plot_models():
    replay = json.loads(
        (OUT / "sys1/replay/expected.json").read_text(encoding="utf-8")
    )[1]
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
    plot_models()
