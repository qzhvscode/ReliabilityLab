"""Prequential plots and the P61 drawing conventions."""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from reliabilitylab.data.registry import load_dataset
from reliabilitylab.experiment import ExperimentSpec, run_experiment
from reliabilitylab.validation.holdout import HoldoutSpec
from reliabilitylab.validation.prequential import plr, u_plot, y_plot
from reliabilitylab.viz.model_plots import plot_board
from reliabilitylab.viz.prequential_plots import plot_plr, plot_u_values, plot_y_plot


def test_three_prequential_plots_are_written(tmp_path):
    us = [0.1, 0.2, 0.35, 0.5, 0.62, 0.7, 0.81, 0.9, 0.95]
    result = u_plot(us)
    assert plot_u_values(us, result, tmp_path, "GO").exists()
    assert plot_y_plot(y_plot(us), tmp_path, "GO").exists()
    curve = plr([-1.0, -1.1, -0.9, -1.2], [-1.4, -1.5, -1.3, -1.6], [1, 2, 3, 4], ("JM", "GO"))
    assert plot_plr([curve], tmp_path, "GO").exists()


def test_prediction_lines_are_dashed_and_legends_carry_rmse(tmp_path, monkeypatch):
    """P61: predicted curves are dashed and every legend entry names its RMSE."""
    figures = []

    def keep(fig=None):
        if fig is not None:
            figures.append(fig)

    monkeypatch.setattr(plt, "close", keep)
    data = load_dataset("ntds")
    result = run_experiment(ExperimentSpec("ntds", ("jm", "go"), "holdout", n_train=26, n_test=5))
    plot_board(data, HoldoutSpec(26, 5), result.models, result.results, tmp_path)

    labels = [
        text.get_text()
        for fig in figures
        for axis in fig.axes
        if axis.get_legend() is not None
        for text in axis.get_legend().get_texts()
    ]
    model_labels = [label for label in labels if label.startswith(("JM", "GO"))]
    assert model_labels and all("RMSE=" in label for label in model_labels)

    dashed = [
        line
        for fig in figures
        for axis in fig.axes
        for line in axis.get_lines()
        if line.get_linestyle() not in ("-", "None", "solid")
    ]
    assert dashed, "prediction curves should be dashed"


def test_missing_density_models_are_rejected_by_the_cli():
    from typer.testing import CliRunner

    from reliabilitylab.cli import app

    result = CliRunner().invoke(
        app, ["diagnose", "ntds", "--start", "26", "--models", "bp,go", "--ref", "GO"]
    )
    assert result.exit_code == 0, result.output
    assert "BP" in result.output
