"""H5 leakage audit: the leaky weights win, the honest ones do not (L1, L2)."""

import pytest

from reliabilitylab.ensemble.audit import AuditSpec, Step, audit_series
from reliabilitylab.validation.metrics import compute_metrics


def _series(predictions, actuals):
    return {
        name: [Step(i + 1, actuals[i], value) for i, value in enumerate(values)]
        for name, values in predictions.items()
    }


def _singles(series):
    return {
        name: compute_metrics([step.actual for step in steps], [step.point for step in steps])
        for name, steps in series.items()
    }


def _report(series, tail, spec=None):
    spec = spec or AuditSpec(10, len(next(iter(series.values()))), 3)
    return audit_series("synthetic", spec, series, tail, _singles(series))


def test_leaky_weights_beat_members_but_honest_static_does_not():
    """L1: two members are each off by a lot in opposite directions.

    Actuals are 100 throughout. X is always 140 (error +40), Y is always 80
    (error −20), so each member's MAE is 40 and 20. The MSE-inverse rule on the
    **test segment itself** yields 1/3 and 2/3 — exactly the weights that cancel:
    0.333·(+40) + 0.667·(−20) = 0. The honest static weights come from a training
    tail where X was nearly perfect, so they are far from the cancelling pair and
    do worse than the best single model.

    C (dynamic) can also discover the cancelling pair after one step, which is
    legitimate: it only ever uses past errors.
    """
    series = _series({"X": [140.0] * 8, "Y": [80.0] * 8}, [100.0] * 8)
    tail = _series({"X": [99.0] * 3, "Y": [120.0] * 3}, [100.0] * 3)
    report = _report(series, tail)

    best_name, best = report.best_single()
    assert (best_name, best.mae) == ("Y", pytest.approx(20.0))

    leaky = report.row("A", "mse")
    assert leaky.metrics.mae == pytest.approx(0.0, abs=1e-9)
    assert dict(leaky.weights) == pytest.approx({"X": 1 / 3, "Y": 2 / 3})

    honest = report.row("B", "mse")
    assert honest.metrics.mae > best.mae  # no free lunch without test truth
    assert honest.metrics.mae > leaky.metrics.mae
    assert dict(honest.weights)["X"] > 0.9  # tail says X was almost perfect

    dynamic = report.row("C", "mse")
    assert dynamic.metrics.mae < best.mae
    assert dynamic.metrics.mae > leaky.metrics.mae


def test_leaky_weights_ignore_training_and_honest_weights_ignore_test():
    """L2: A depends only on the test segment; B only on the training tail."""
    series = _series(
        {"X": [140.0, 130.0, 120.0, 110.0], "Y": [80.0, 90.0, 95.0, 99.0]}, [100.0] * 4
    )
    tail = _series({"X": [101.0] * 3, "Y": [95.0] * 3}, [100.0] * 3)
    other_tail = _series({"X": [140.0] * 3, "Y": [80.0] * 3}, [100.0] * 3)

    base = _report(series, tail)
    changed_training = _report(series, other_tail)
    assert dict(base.row("A", "mse").weights) == pytest.approx(
        dict(changed_training.row("A", "mse").weights)
    )
    assert dict(base.row("B", "mse").weights) != pytest.approx(
        dict(changed_training.row("B", "mse").weights)
    )

    other_test = _series(
        {"X": [70.0, 60.0, 50.0, 40.0], "Y": [130.0, 140.0, 150.0, 160.0]}, [100.0] * 4
    )
    changed_test = _report(other_test, tail)
    assert dict(base.row("B", "mse").weights) == pytest.approx(
        dict(changed_test.row("B", "mse").weights)
    )
    assert dict(base.row("A", "mse").weights) != pytest.approx(
        dict(changed_test.row("A", "mse").weights)
    )


def test_dynamic_weights_at_step_k_ignore_later_test_values():
    """L2: C's weights never look forward, even when later actuals change."""
    from reliabilitylab.ensemble.audit import _dynamic

    actuals = [100.0] * 6
    predictions = {
        "X": [140.0, 130.0, 150.0, 90.0, 120.0, 80.0],
        "Y": [70.0, 80.0, 60.0, 110.0, 90.0, 130.0],
    }
    changed = [*actuals]
    changed[3] = 500.0  # target index 4

    _, before = _dynamic("mse", _series(predictions, actuals))
    _, after = _dynamic("mse", _series(predictions, changed))
    # The changed error at index 4 is only visible from step 5 onwards.
    for earlier, later in zip(before[:4], after[:4], strict=True):
        assert later == pytest.approx(earlier)
    assert before[4] != pytest.approx(after[4])


def test_boundary_estimate_stays_predictable():
    """ISS with beta to 0 is a boundary fit that H1 still predicts with."""
    from reliabilitylab.ensemble.audit import ready_for_prediction
    from reliabilitylab.models.base import FitResult, FitStatus

    class Boundary:
        def _prediction_ready(self) -> bool:
            return True

    class Plain:
        pass

    fit = FitResult("ISS", {"beta": 0.0}, None, -1.0, 2.0, 25, FitStatus.AT_BOUNDARY, (), "", 0.0)
    assert ready_for_prediction(Boundary(), fit) is True
    assert ready_for_prediction(Plain(), fit) is False
    failed = FitResult("JM", {}, None, -1.0, 2.0, 25, FitStatus.FAILED, (), "", 0.0)
    assert ready_for_prediction(Plain(), failed) is False


def test_best_single_skips_low_coverage_members():
    """A member with one point cannot be the benchmark for the whole segment."""
    series = {
        "FULL": [Step(i + 1, 100.0, 120.0) for i in range(8)],  # MAE 20, 8/8
        "SHORT": [Step(i + 1, 100.0, 101.0) for i in range(8)],  # MAE 1 but one point
    }
    series["SHORT"] = [
        series["SHORT"][0],
        *[Step(i + 1, 100.0, None) for i in range(1, 8)],
    ]
    tail = {
        "FULL": [Step(i + 1, 100.0, 100.0) for i in range(3)],
        "SHORT": [Step(i + 1, 100.0, 100.0) for i in range(3)],
    }
    report = _report(series, tail)
    assert report.best_single()[0] == "FULL"
    assert report.best_single(min_coverage=0.0)[0] == "SHORT"
    assert report.coverage("SHORT") == pytest.approx(1 / 8)
