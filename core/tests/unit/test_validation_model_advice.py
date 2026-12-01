"""Training-only recommendations and exact grouped-count likelihood."""

import math

import numpy as np
import pytest
from scipy.stats import poisson

from reliabilitylab.data.contracts import from_failure_times, from_grouped
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.models.formula import formula_model
from reliabilitylab.validation.model_advice import (
    MIN_COMMON_POINTS,
    CandidateFormula,
    FitAssessment,
    ModelScore,
    PreparedAdvice,
    advice_training_data,
    evaluate_model_advice,
    rank_model_candidates,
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


def test_sys1_event_advice_ignores_perturbed_holdout():
    data = load_dataset("sys1")
    n_train = 68
    times = data.times.copy()
    times[n_train:] = times[n_train - 1] + 10000 * np.arange(1, data.n - n_train + 1)
    changed = from_failure_times(times, end_time=times[-1] + 100, unit=data.unit)
    candidates = (
        CandidateFormula("power", "a*t^b"),
        CandidateFormula("fault_linear", "a*(-expm1(-b*t))+c*(t+expm1(-b*t)/b)"),
    )
    expected = evaluate_model_advice(data, n_train, candidates, tags=("fault_introduction",))
    assert expected == evaluate_model_advice(
        changed, n_train, candidates, tags=("fault_introduction",)
    )
    assert expected[0].evaluation_target == "failure_interval"
    assert any(row.rank is not None for row in expected[1])


@pytest.mark.parametrize("n_common", [0, MIN_COMMON_POINTS - 1, MIN_COMMON_POINTS])
def test_only_enough_common_points_allow_ranking(monkeypatch, n_common):
    from reliabilitylab.validation import model_advice

    data = from_failure_times(range(1, 12), unit="days")
    assessment = FitAssessment(True, (), 11, 7, "failure_interval", "STABLE", (), ())
    prepared = PreparedAdvice(assessment, data, 4, 0, {})
    monkeypatch.setattr(
        model_advice,
        "_evaluate",
        lambda *_: (ModelScore("FLAT", "ok"), {i: 2.0 for i in range(4, 4 + n_common)}),
    )
    _, (row,) = rank_model_candidates(prepared, [CandidateFormula("flat", "a*t")])
    assert row.score.n_common == n_common
    assert row.score.mae == (1.0 if n_common else None)
    if n_common < MIN_COMMON_POINTS:
        assert row.rank is None
        assert str(MIN_COMMON_POINTS) in row.reason
    else:
        assert row.rank == 1
        assert row.reason is None


def test_advice_uses_anchored_ties_and_competition_ranks(monkeypatch):
    from reliabilitylab.validation import model_advice

    data = from_failure_times(range(1, 12), unit="days")
    assessment = FitAssessment(True, (), 11, 7, "failure_interval", "STABLE", (), ())
    prepared = PreparedAdvice(assessment, data, 4, 0, {})
    offsets = {"FIRST": 100.0, "NEAR": 100.099, "OUTSIDE": 100.101}

    def evaluate(factory, *_):
        return ModelScore(factory.name, "ok"), dict.fromkeys(
            range(4, 11), 1 + offsets[factory.name]
        )

    monkeypatch.setattr(model_advice, "_evaluate", evaluate)
    _, rows = rank_model_candidates(
        prepared, [CandidateFormula(key.lower(), "a*t") for key in offsets]
    )
    assert [row.rank for row in rows] == [1, 1, 3]
