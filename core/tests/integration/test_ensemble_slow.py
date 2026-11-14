"""End-to-end E5: sys1 rolling board with four ensembles and eight single models."""

import pytest

from reliabilitylab.ensemble.rolling import combine_all
from reliabilitylab.experiment import ExperimentSpec, model_registry, run_experiment
from reliabilitylab.validation.rolling import RollingSpec, compare_rolling


@pytest.mark.slow
def test_sys1_all_models_and_ensembles_rank_together():
    registry = model_registry()
    result = run_experiment(
        ExperimentSpec("sys1", tuple(registry), "rolling", rolling=RollingSpec(68), tune=True),
        record_logpdf=True,
    )
    combined = combine_all(result.results)
    results = {**result.results, **combined}
    board = compare_rolling(results)
    assert len(results) == 12
    assert set(combined) == {"ENS-EQ", "ENS-MSE", "ENS-VAR", "ENS-PLR"}
    assert len(board.indices) == 68
    assert set(board.common) == set(results)
    assert all(rank is not None for rank in board.ranks.values())
    assert all(rank is not None for rank in board.comparable_ranks.values())
