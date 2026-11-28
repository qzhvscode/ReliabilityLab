"""Seeded lab studies retain fit failures and test profile coverage at truth."""

import json

import pytest
from typer.testing import CliRunner

from reliabilitylab.cli import app
from reliabilitylab.validation.simulation import simulate


@pytest.mark.parametrize(
    ("model", "params"),
    [
        ("go", {"a": 70, "b": 0.015}),
        ("mo", {"lambda0": 0.4, "theta": 0.04}),
        ("delayed_s", {"a": 70, "b": 0.015}),
    ],
)
def test_simulation_provenance_and_denominators(model, params):
    first = simulate(model, params, horizon=200, reps=7, seed=3)
    assert first == simulate(model, params, horizon=200, reps=7, seed=3)
    assert first.label == "模拟数据"
    assert sum(first.statuses.values()) == 7
    assert len({entry.seed for entry in first.replications}) == 7
    assert first.statuses["ok"] >= 1
    for summary in first.parameters.values():
        assert summary.wald_ok.total == first.statuses["ok"]
        assert summary.profile_ok.total == first.statuses["ok"]
        assert summary.wald_all.total == summary.profile_all.total == 7
        assert summary.wald_ok.covered == summary.wald_all.covered
        assert summary.profile_ok.covered == summary.profile_all.covered


def test_no_events_count_as_failed_and_never_covered():
    report = simulate("go", {"a": 0.01, "b": 0.01}, horizon=1, reps=3, seed=0)
    assert report.statuses == {"failed": 3}
    assert report.parameters["a"].wald_ok.rate is None
    assert report.parameters["a"].wald_all.rate == 0
    assert report.parameters["a"].profile_all.rate == 0


def test_simulate_cli_reports_coverage_and_rejects_duplicate_parameter():
    args = ["simulate", "--model", "go", "--horizon", "50", "--reps", "2"]
    result = CliRunner().invoke(app, [*args, "--params", "a=30,b=0.05"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["label"] == "模拟数据"
    bad = CliRunner().invoke(app, [*args, "--params", "a=30,a=40,b=0.05"])
    assert bad.exit_code == 2
