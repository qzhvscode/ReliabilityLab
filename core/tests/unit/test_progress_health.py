"""Progress, cancellation and the data health check."""

import numpy as np
import pytest

from reliabilitylab.data.contracts import from_failure_times, from_grouped, from_intervals
from reliabilitylab.data.registry import list_datasets, load_dataset
from reliabilitylab.decision.health import EXPONENTIAL_OUTLIER_SHARE, health_findings
from reliabilitylab.experiment import ExperimentSpec, run_experiment
from reliabilitylab.validation.rolling import RollingSpec, RunCancelled

ROLLING = ExperimentSpec("ntds", ("go", "mo"), "rolling", rolling=RollingSpec(start=28))


def test_progress_counts_every_step_once_and_changes_nothing():
    seen = []
    with_progress = run_experiment(ROLLING, on_progress=seen.append)
    plain = run_experiment(ROLLING)
    assert [p.done for p in seen] == [0, *range(1, 7), 6, 6, *range(7, 13), 12]
    assert {p.total for p in seen} == {12}
    assert [p.model for p in seen[:8]] == ["GO"] * 8
    for name in ("GO", "MO"):
        a, b = with_progress.results[name].points, plain.results[name].points
        assert [p.forecast for p in a] == [p.forecast for p in b]


def test_holdout_reports_start_and_end_of_each_model():
    seen = []
    spec = ExperimentSpec("ntds", ("go", "mo"), "holdout", n_train=26, n_test=5)
    run_experiment(spec, on_progress=seen.append)
    assert [p.done for p in seen] == [0, 5, 5, 10]


@pytest.mark.parametrize("stop_at", [0, 3, 8])
def test_cancellation_abandons_the_run_instead_of_failing_a_model(stop_at):
    def stop(progress):
        if progress.done >= stop_at:
            raise RunCancelled

    with pytest.raises(RunCancelled):
        run_experiment(ROLLING, on_progress=stop)


def _by_code(data):
    return {f.code: f for f in health_findings(data)}


def test_every_builtin_dataset_can_be_checked():
    for name in list_datasets():
        found = health_findings(load_dataset(name))
        assert found and all(f.statement and f.method and f.topic == "data" for f in found)


def test_known_facts_about_sys1():
    found = _by_code(load_dataset("sys1"))
    zeros = np.flatnonzero(load_dataset("sys1").intervals == 0)
    assert found["zero_intervals"].evidence["count"] == len(zeros) > 0
    assert found["sample_size"].level == "info"


def test_each_rule_fires_on_a_constructed_case():
    few = _by_code(from_intervals([1.5, 2.25, 7.1], unit="h"))
    assert few["sample_size"].level == "warning"
    assert few["longest_interval"].level == "notice"
    coarse = _by_code(from_intervals([60.0, 120.0, 180.0, 60.0] * 10, unit="seconds"))
    assert coarse["granularity"].evidence["step"] == 60
    assert coarse["ties"].level == "notice"
    mixed = _by_code(from_intervals([60.0, 120.0, 181.0, 61.0, 240.0, 300.0], unit="seconds"))
    assert mixed["granularity"].evidence["divisible_by_60"] == pytest.approx(4 / 6)
    tail = _by_code(from_failure_times([1.0, 2.5, 4.0], 10.0, unit="h"))
    assert tail["censored_tail"].evidence["tail"] == 6.0
    grouped = _by_code(from_grouped([0, 1, 2, 5], [0, 0, 3], unit="week"))
    assert grouped["grouped"].level == "notice"
    assert grouped["empty_bins"].level == "notice" and grouped["bin_width"].level == "notice"


def test_the_exponential_reference_share_is_correct():
    x = np.random.default_rng(0).exponential(5.0, 400_000)
    q1, q3 = np.percentile(x, [25, 75])
    assert np.mean(x > q3 + 1.5 * (q3 - q1)) == pytest.approx(EXPONENTIAL_OUTLIER_SHARE, abs=2e-3)


def test_health_check_never_changes_the_data():
    data = load_dataset("sys1")
    before = data.intervals.copy()
    health_findings(data)
    assert np.array_equal(before, data.intervals)
