"""BP and training-only hyperparameter search (textbook 6.3.1, eq. 6.55)."""

import math

import numpy as np
import pytest

from reliabilitylab.data.contracts import from_failure_times, from_intervals
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.models.base import FitStatus, PredStatus
from reliabilitylab.models.bp import BP
from reliabilitylab.models.datadriven import NEGATIVE, DataDrivenModel, TrainOutcome
from reliabilitylab.solvers import default_fit_config
from reliabilitylab.solvers.tuning import TimeSeriesTuner, textbook_fitness
from reliabilitylab.validation.holdout import HoldoutSpec, run_holdout


def _series(n=60, seed=0):
    rng = np.random.default_rng(seed)
    return np.abs(np.sin(np.arange(n) / 3) * 50 + rng.normal(0, 5, n)) + 10


def test_b1_seed_reproducibility():
    data = from_intervals(_series(), unit="h")
    a, b, c = BP(seed=1), BP(seed=1), BP(seed=2)
    for m in (a, b, c):
        assert m.fit(data, default_fit_config()).status is FitStatus.OK
    pa, pb, pc = (m.predict_next(data).point for m in (a, b, c))
    assert pa == pb
    assert pa != pc
    assert a.fit_result.params["seed"] == 1


def test_b2_normalisation_uses_training_segment_only():
    data = from_intervals(_series(70), unit="h")
    changed = from_intervals(np.r_[_series(70)[:50], np.full(20, 1e6)], unit="h")
    spec = HoldoutSpec(50, 20, "conditional")
    first = run_holdout(BP(seed=0), data, spec, default_fit_config())
    second = run_holdout(BP(seed=0), changed, spec, default_fit_config())
    # 测试段改成 10⁶，训练得到的归一化参数与模型完全不变
    for key in ("scale_min", "scale_max", "train_loss"):
        assert first.fit.params[key] == second.fit.params[key]
    assert first.points[0].predicted == second.points[0].predicted


class Spy(DataDrivenModel):
    """Records the longest series it was ever shown; predicts the last value."""

    name = "spy"
    longest = 0

    def __init__(self, lag: int = 1):
        self.lag = lag

    def _train(self, series, config):
        Spy.longest = max(Spy.longest, len(series))
        return TrainOutcome({"lag": float(self.lag)})

    def _one_step(self, series):
        Spy.longest = max(Spy.longest, len(series))
        return float(series[-self.lag])

    def describe(self):
        raise NotImplementedError


def test_b3_tuner_never_sees_beyond_training():
    Spy.longest = 0
    train = from_intervals(_series(40), unit="h")
    result = TimeSeriesTuner().grid(
        lambda **p: Spy(**p), {"lag": (1, 2, 3)}, train, default_fit_config()
    )
    assert Spy.longest < 40  # 验证尾段的最后一步只看到前 39 个间隔
    assert (result.n_fit, result.n_validation) == (32, 8)
    assert len(result.trials) == 3 and result.best["lag"] in (1, 2, 3)


def test_b4_negative_prediction_is_kept(monkeypatch):
    data = from_intervals(_series(), unit="h")
    model = BP(seed=0)
    model.fit(data, default_fit_config())
    monkeypatch.setattr(model._net, "predict", lambda x: np.array([-5.0]))  # 归一化空间中的 −5
    f = model.predict_next(data)
    assert f.status is PredStatus.OK and f.reason == NEGATIVE and f.point < 0


def test_b5_insufficient_samples_fail():
    result = BP(d=5).fit(from_intervals(np.arange(1.0, 15.0), unit="h"), default_fit_config())
    assert result.status is FitStatus.FAILED
    assert "样本不足" in result.warnings[0]
    flat = BP(d=3).fit(from_intervals(np.ones(30), unit="h"), default_fit_config())
    assert flat.status is FitStatus.FAILED


def test_textbook_fitness_formula():
    # 训练段 lo = 0、hi = 10：t′ = 0.08t + 0.1；实测 5 → 0.5，预测 6 → 0.58，相对误差 0.16
    assert textbook_fitness(np.array([5.0]), np.array([6.0]), 0.0, 10.0) == pytest.approx(0.16)
    with pytest.warns(RuntimeWarning, match="normalized-zero indices"):
        assert math.isnan(textbook_fitness(np.array([-1.25]), np.array([1.0]), 0.0, 10.0))


@pytest.mark.parametrize("name,n_train", [("sys1", 100), ("sys3", 25)])
def test_b6_real_data_runs(name, n_train):
    data = load_dataset(name)
    result = BP(seed=0).fit(
        from_failure_times(data.times[:n_train], unit=data.unit), default_fit_config()
    )
    assert result.status in (FitStatus.OK, FitStatus.NOT_CONVERGED)


def test_tuning_records_raw_and_normalized_zero_separately():
    # lo=20, hi=100: original 10 maps to 0, original 0 maps to -0.1.
    train = from_intervals([20, 100, 40, 60, 50, 30, 40, 50, 60, 10, 0, 50], unit="h")
    result = TimeSeriesTuner().grid(
        lambda **p: Spy(**p), {"lag": (1,)}, train, default_fit_config()
    )
    assert result.n_fit == 9 and result.n_validation == 3
    assert (result.n_zero_normalized, result.zero_normalized_indices) == (1, (10,))
    assert (result.n_zero_raw, result.zero_raw_indices) == (1, (11,))
    assert math.isfinite(result.fitness)


def test_tuning_all_zero_denominators_reports_indices():
    train = from_intervals([20, 100, 40, 60, 50, 30, 40, 50, 60, 10, 10, 10], unit="h")
    with pytest.raises(ValueError, match=r"normalized-zero indices=\(10, 11, 12\)"):
        TimeSeriesTuner().grid(lambda **p: Spy(**p), {"lag": (1,)}, train, default_fit_config())


def test_fitness_excludes_both_zero_categories_and_overlap():
    # lo=20, hi=100: 10 maps to zero; raw zero maps to -0.1.
    with pytest.warns(RuntimeWarning, match="raw-zero"):
        value = textbook_fitness(
            np.array([10.0, 0.0, 50.0]), np.array([99.0, 99.0, 50.0]), 20.0, 100.0
        )
    assert value == 0.0
    # lo=10, hi=90: raw zero also maps to zero; exclude once.
    with pytest.warns(RuntimeWarning, match="raw-zero"):
        value = textbook_fitness(np.array([0.0, 50.0]), np.array([100.0, 50.0]), 10.0, 90.0)
    assert value == 0.0
