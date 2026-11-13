"""Rolling forecast causality, refitting, common scoring and orchestration."""

import math
from dataclasses import replace

import pytest
import yaml

from reliabilitylab.data.contracts import from_failure_times, from_intervals
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.experiment import ExperimentSpec, run_experiment
from reliabilitylab.models.arima import ARIMA
from reliabilitylab.models.base import FitResult, FitStatus, IntervalForecast, PredStatus
from reliabilitylab.models.jm import JM
from reliabilitylab.solvers import default_fit_config
from reliabilitylab.validation.rolling import RollingSpec, compare_rolling, run_rolling


class Spy:
    name = "SPY"

    def __init__(self, fail=None):
        self.fitted = []
        self.seen = []
        self.fail = fail

    def fit(self, data, config):
        self.fitted.append(data.n)
        self.seen.append(("fit", data.n, data.end_time))
        status = FitStatus.FAILED if data.n == self.fail else FitStatus.OK
        return FitResult(
            self.name,
            {},
            None,
            math.nan,
            math.nan,
            data.n,
            status,
            ("fit failed",) if status is FitStatus.FAILED else (),
            "spy",
            0,
        )

    def predict_next(self, data):
        self.seen.append(("predict", data.n, data.end_time))
        return IntervalForecast(data.n + 1, 1.0, 1.0, PredStatus.OK, point=1.0)


def test_rolling_no_leakage_and_refit():
    data = from_intervals(range(1, 16), unit="days")
    spy = Spy()
    result = run_rolling(lambda: spy, data, RollingSpec(5, 1), default_fit_config())
    assert len(result.points) == 10
    assert spy.seen == [
        (kind, i, float(data.times[i - 1])) for i in range(5, 15) for kind in ("fit", "predict")
    ]
    spy = Spy()
    result = run_rolling(lambda: spy, data, RollingSpec(5, 3), default_fit_config())
    assert spy.fitted == [5, 8, 11, 14]
    assert sum(p.refitted for p in result.points) == 4
    with pytest.raises(ValueError):
        run_rolling(Spy, data, RollingSpec(5, 0), default_fit_config())


def test_failed_step_and_common_intersection():
    data = from_intervals(range(1, 13), unit="days")
    a = run_rolling(Spy, data, RollingSpec(5), default_fit_config())
    b = run_rolling(lambda: Spy(7), data, RollingSpec(5), default_fit_config())
    assert [p.i for p in b.points if p.forecast.point is None] == [7]
    board = compare_rolling({"a": a, "b": b})
    assert board.indices == (6, 7, 9, 10, 11, 12)
    assert board.warning and board.ranks["a"] is not None
    empty = replace(
        b,
        points=tuple(
            replace(p, forecast=replace(p.forecast, status=PredStatus.FAILED, point=None))
            for p in b.points
        ),
    )
    assert compare_rolling({"a": a, "b": empty}).indices == ()
    assert compare_rolling({"a": a, "b": empty}).ranks == {"a": None, "b": None}


def test_ntds_classical_and_jm_consistency():
    data = load_dataset("ntds")
    config = default_fit_config()
    for start in (20, 26):
        result = run_rolling(JM, data, RollingSpec(start), config)
        history = from_failure_times(data.times[:start], unit=data.unit)
        model = JM()
        fit = model.fit(history, config)
        expected = model.predict_next(history)
        assert result.points[0].forecast.status == expected.status
        assert result.points[0].forecast.point == expected.point
        if start == 20:
            assert fit.status is FitStatus.NOT_IDENTIFIABLE and expected.point is None
        else:
            assert fit.status is FitStatus.OK and expected.point == pytest.approx(
                19.402056, rel=1e-6
            )
    result = run_experiment(
        ExperimentSpec("ntds", ("jm", "go", "mo"), "rolling", rolling=RollingSpec(20))
    )
    assert set(result.results) == {"JM", "GO", "MO"}


def test_arima_fixed_order_bypasses_selection(monkeypatch):
    data = load_dataset("ntds")
    model = ARIMA(order=(1, 0, 1))
    monkeypatch.setattr(model, "_choose_d", lambda *args: pytest.fail("order search called"))
    seen = []
    original = model._fit_order

    def capture(series, p, d, q):
        seen.append((p, d, q))
        return original(series, p, d, q)

    monkeypatch.setattr(model, "_fit_order", capture)
    model.fit(from_failure_times(data.times[:26], unit=data.unit), default_fit_config())
    assert seen == [(1, 0, 1)]
    assert len(model._results.arparams) == len(model._results.maparams) == 1


def test_experiment_isolates_model_failure(monkeypatch):
    import reliabilitylab.experiment as module

    class Broken:
        def __init__(self):
            raise RuntimeError("test failure")

    monkeypatch.setattr(module, "model_registry", lambda: {"broken": Broken, "jm": JM})
    result = run_experiment(
        ExperimentSpec("ntds", ("broken", "jm"), "rolling", rolling=RollingSpec(26))
    )
    assert result.results["BROKEN"].fit.status is FitStatus.FAILED
    assert result.results["JM"].points[0].forecast.point is not None
    assert result.common.indices == ()


def test_commit_source_does_not_depend_on_current_directory(monkeypatch, tmp_path):
    import subprocess
    from pathlib import Path

    import reliabilitylab.experiment as module

    expected = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=Path(module.__file__).resolve().parents[3],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    monkeypatch.chdir(tmp_path)
    assert module._commit() == expected


def test_experiment_records_raw_and_normalized_zeros(monkeypatch):
    import reliabilitylab.experiment as module

    class FakeTuner:
        def grid(self, factory, grid, initial, config):
            from types import SimpleNamespace

            return SimpleNamespace(
                best={},
                fitness=0.0,
                n_fit=9,
                n_validation=3,
                n_zero_normalized=1,
                zero_normalized_indices=(10,),
                n_zero_raw=1,
                zero_raw_indices=(11,),
            )

        def split(self, length):
            return 9, 3

    # Validation intervals 10 and 0 are normalized-zero and raw-zero respectively.
    data = from_intervals([20, 100, 40, 60, 50, 30, 40, 50, 60, 10, 0, 50, 60], unit="h")
    monkeypatch.setattr(module, "load_dataset", lambda name: data)
    # Synthetic in-memory data has no registry metadata; supply its version tag.
    monkeypatch.setattr(module, "dataset_sha256", lambda name: "0" * 64)
    monkeypatch.setattr(module, "model_registry", lambda: {"bp": Spy})
    monkeypatch.setattr(module, "TimeSeriesTuner", FakeTuner)
    result = run_experiment(
        ExperimentSpec("synthetic", ("bp",), "rolling", rolling=RollingSpec(12), tune=True)
    )
    record = result.tuning["BP"]
    assert (record["n_zero_raw"], record["zero_raw_indices"]) == (1, [11])
    assert (record["n_zero_normalised"], record["zero_normalised_indices"]) == (1, [10])


def test_experiment_records_registry_dataset_sha256():
    """M1: the checksum comes from registry metadata, never from the database row."""
    from reliabilitylab.data.registry import DEFAULT_ROOT, dataset_sha256

    result = run_experiment(ExperimentSpec("ntds", ("jm",), "holdout", n_train=26, n_test=5))
    info = yaml.safe_load((DEFAULT_ROOT / "ntds" / "metadata.yaml").read_text(encoding="utf-8"))
    assert result.dataset_sha256 == info["sha256"] == dataset_sha256("ntds")
    assert len(result.dataset_sha256) == 64


def test_two_tier_board_coverage_and_boundary_count():
    data = from_intervals(range(1, 13), unit="days")
    good = run_rolling(Spy, data, RollingSpec(5), default_fit_config())
    sparse = replace(
        good,
        points=tuple(
            p
            if j < 3
            else replace(p, forecast=replace(p.forecast, status=PredStatus.FAILED, point=None))
            for j, p in enumerate(good.points)
        ),
    )
    board = compare_rolling({"good": good, "sparse": sparse})
    assert board.indices == (6, 7, 8)
    assert board.eligible == ("good",) and board.excluded == {"sparse": 3 / 7}
    assert board.comparable_indices == tuple(range(6, 13))
    assert board.comparable_ranks["good"] == 1 and board.comparable_ranks["sparse"] is None
    # Exactly 50% is included; zero eligible models gives empty comparisons.
    half_good = replace(good, points=good.points[:6])
    half_sparse = replace(
        half_good,
        points=tuple(
            p
            if j < 3
            else replace(p, forecast=replace(p.forecast, status=PredStatus.FAILED, point=None))
            for j, p in enumerate(half_good.points)
        ),
    )
    assert "half" in compare_rolling({"half": half_sparse}).eligible
    all_bad = replace(
        half_sparse,
        points=tuple(
            replace(p, forecast=replace(p.forecast, status=PredStatus.FAILED, point=None))
            for p in half_sparse.points
        ),
    )
    assert compare_rolling({"bad": all_bad}).comparable_indices == ()


def test_iss_boundary_prediction_and_jm_boundary():
    from reliabilitylab.models.go import GO
    from reliabilitylab.models.iss import ISS

    data = load_dataset("sys1")
    history = from_failure_times(data.times[:100], unit=data.unit)
    cfg = default_fit_config()
    iss, go = ISS(), GO()
    boundary = iss.fit(history, cfg)
    fitted_go = go.fit(history, cfg)
    assert boundary.status is FitStatus.AT_BOUNDARY and fitted_go.status is FitStatus.OK
    forecast = iss.predict_next(history)
    assert forecast.status is PredStatus.OK and "boundary_estimate" in forecast.reason
    assert forecast.point == pytest.approx(go.predict_next(history).point, rel=1e-6)
    assert iss.predict(1)[0].index == 101
    valid_result = iss.fit_result
    iss.fit_result = replace(valid_result, warnings=())
    assert iss.predict_next(history).status is PredStatus.NOT_FITTED
    iss.fit_result = replace(valid_result, params={**valid_result.params, "beta": 0.1})
    assert iss.predict_next(history).status is PredStatus.NOT_FITTED
    result = run_rolling(ISS, data, RollingSpec(100, end=101), cfg)
    assert result.points[0].forecast.status is PredStatus.OK
    assert "boundary_estimate" in result.points[0].forecast.reason
    jm = JM()
    jm.fit(history, cfg)
    jm.fit_result = replace(jm.fit_result, status=FitStatus.AT_BOUNDARY)
    assert jm.predict_next(history).status is PredStatus.NOT_FITTED
