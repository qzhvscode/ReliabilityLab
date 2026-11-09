"""End-to-end H1 workload when all eight registered models are available."""

import time

import pytest

from reliabilitylab.experiment import ExperimentSpec, model_registry, run_experiment
from reliabilitylab.validation.rolling import RollingSpec


@pytest.mark.slow
def test_sys1_all_models_under_ten_minutes():
    registry = model_registry()
    if "gm11" not in registry:
        pytest.skip("GM11 is delivered in the independent T3.5 PR")
    start = time.monotonic()
    result = run_experiment(
        ExperimentSpec("sys1", tuple(registry), "rolling", rolling=RollingSpec(68), tune=True)
    )
    assert len(result.results) == 8
    assert all(len(run.points) == 68 for run in result.results.values())
    assert time.monotonic() - start < 600
