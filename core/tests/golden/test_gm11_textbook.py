"""Textbook tables 6.3–6.4, p106: G7–G12 and independent LS example."""

import numpy as np
import pytest
from typer.testing import CliRunner

from reliabilitylab.cli import app
from reliabilitylab.data.contracts import from_intervals
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.models.base import FitStatus, PredStatus
from reliabilitylab.models.datadriven import InsufficientHistory
from reliabilitylab.models.gm11 import GM11, fit_window
from reliabilitylab.solvers import default_fit_config
from reliabilitylab.validation.textbook import replicate_table_6_3_6_4_gm


@pytest.mark.parametrize(
    "m,expected,alphas,mean",
    [
        (
            7,
            [67.569140, 61.180073, 63.029223, 14.200139, 20.602674],
            [0.084449, 0.074270, 0.071190, 0.054299, 0.057597],
            0.068361,
        ),
        (
            9,
            [67.132947, 69.624421, 63.030928, 28.706099, 10.699666],
            [0.080307, 0.066170, 0.064765, 0.078144, 0.083209],
            0.074519,
        ),
    ],
)
def test_textbook(m, expected, alphas, mean):
    result = replicate_table_6_3_6_4_gm(m)
    assert result.convention == "textbook_mixed"
    assert result.textbook_intervals == pytest.approx(expected, abs=1e-4)
    assert result.alphas == pytest.approx(alphas, abs=1e-5)
    assert result.mean_alpha == pytest.approx(mean, abs=1e-5)
    assert result.grade == 3


def test_first_window_and_consistent_intervals():
    data = load_dataset("ntds")
    fit = fit_window(data.times[19:26])
    assert fit.a == pytest.approx(-0.14804643, rel=1e-6)
    assert fit.b == pytest.approx(105.659804, rel=1e-6)
    assert fit.next_time == pytest.approx(317.569140, rel=1e-6)
    values = replicate_table_6_3_6_4_gm(7).actual_based_intervals
    assert values == pytest.approx([67.5691, 41.7492, 57.7784, 59.9786, 71.5812], abs=1e-3)


def test_gm_independent_example_and_failures():
    w = fit_window(np.array([2.874, 3.278, 3.337, 3.390, 3.679]))
    assert w.a == pytest.approx(-0.0372044, abs=1e-7)
    assert w.b == pytest.approx(3.0653633, abs=1e-6)
    model = GM11(m=4)
    fit = model.fit(from_intervals([1, 0, 0, 0], unit="days"), default_fit_config())
    assert fit.status is FitStatus.FAILED and not fit.params
    with pytest.raises(ValueError, match="singular"):
        fit_window(np.array([1.0, -1.0, 1.0, -1.0]))
    with pytest.raises(InsufficientHistory):
        model._one_step(np.array([1, 2, 3]))
    with pytest.raises(ValueError):
        GM11(3)


def test_predict_history_and_recursive_are_distinct():
    data = load_dataset("ntds")
    model = GM11()
    model.fit(from_intervals(data.intervals[:26], unit="days"), default_fit_config())
    conditional = model.predict_next(from_intervals(data.intervals[:27], unit="days"))
    multi = model.predict(2)
    assert conditional.status is PredStatus.OK and conditional.basis == "regression_point"
    assert conditional.point == pytest.approx(41.749213, abs=1e-5)
    assert multi[1].basis == "recursive_point"
    assert multi[1].point != pytest.approx(conditional.point)
    assert model.fit_result.params["alpha"] == pytest.approx(0.084448825)


def test_textbook_cli_registers_gm():
    result = CliRunner().invoke(app, ["board", "textbook"])
    assert result.exit_code == 0, result.output
    assert "GM11 m=7" in result.output and "GM11 m=9" in result.output
    assert "textbook_mixed" in result.output


def test_future_observations_do_not_change_current_prediction():
    from reliabilitylab.validation.holdout import HoldoutSpec, run_holdout

    data = load_dataset("ntds")
    changed = from_intervals([*data.intervals[:27], *([1000] * (data.n - 27))], unit="days")
    spec = HoldoutSpec(26, 5, "conditional")
    original = run_holdout(GM11(), data, spec, default_fit_config())
    altered = run_holdout(GM11(), changed, spec, default_fit_config())
    assert original.points[0].predicted == pytest.approx(altered.points[0].predicted)
    assert original.points[1].predicted == pytest.approx(altered.points[1].predicted)
    assert original.points[2].predicted != pytest.approx(altered.points[2].predicted)
