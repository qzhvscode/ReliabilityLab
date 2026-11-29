"""Training-only recommendations and exact grouped-count likelihood."""

import math

import numpy as np
import pytest
from scipy.stats import poisson

from reliabilitylab.data.contracts import from_failure_times, from_grouped
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.models.formula import formula_model
from reliabilitylab.validation.model_advice import (
    CandidateFormula,
    advice_training_data,
    evaluate_model_advice,
)


def test_event_prefix_excludes_future_times_censor_and_log():
    data = from_failure_times([1, 1, 3, 7, 11], end_time=30, unit="days")
    train = advice_training_data(data, 3)
    assert train.times.tolist() == [1, 1, 3]
    assert train.end_time == 3
    assert not train.meta.censored
    assert train.log is not data.log
    for invalid in (True, 1, 5, 6):
        with pytest.raises(ValueError, match="n_train"):
            advice_training_data(data, invalid)


def test_formula_grouped_objective_uses_exact_poisson_increment_likelihood():
    data = from_grouped([0, 2, 3, 4], [5, 0, 2], unit="days")
    model = formula_model("linear_test", "a*t")()
    problem = model.estimation_problem(data)
    rate = 1.5
    expected = -float(poisson.logpmf(data.counts, rate * np.diff(data.edges)).sum())
    assert math.isclose(problem.neg_log_lik(np.array([rate])), expected, rel_tol=1e-12)


def test_tohma_candidate_rank_and_scores_ignore_perturbed_holdout():
    data = load_dataset("tohma")
    n_train = 83
    counts = data.counts.copy()
    counts[n_train:] = 10_000
    edges = data.edges.copy()
    edges[n_train + 1 :] += 1000
    perturbed = from_grouped(edges, counts, unit=data.unit)
    candidates = (
        CandidateFormula("power", "a*t^b"),
        CandidateFormula("flat", "a*t"),
        CandidateFormula("invalid", "a+unknown(t)"),
    )
    original = evaluate_model_advice(data, n_train, candidates)
    changed = evaluate_model_advice(perturbed, n_train, candidates)
    assert original == changed
    assessment, results = original
    assert assessment.evaluation_target == "interval_failure_count"
    assert assessment.n_validation == 17
    assert {results[0].rank, results[1].rank} == {1, 2}
    assert results[0].score.n_common > 0
    assert {item.n_common for item in assessment.builtins if item.mae is not None} == {
        results[0].score.n_common
    }
    assert results[2].step == "parse"
    assert results[2].rank is None
