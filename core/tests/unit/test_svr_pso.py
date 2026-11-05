"""SVR (textbook 6.3.2, eqs. 6.52–6.57) and PSO (eq. 6.56)."""

import numpy as np
import pytest

from reliabilitylab.data.contracts import from_failure_times, from_intervals
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.models.base import FitStatus
from reliabilitylab.models.svr import SVR
from reliabilitylab.solvers import default_fit_config
from reliabilitylab.solvers.pso import ParticleSwarm
from reliabilitylab.solvers.tuning import SVR_SPACE, TimeSeriesTuner


def sphere(x):
    return float(np.sum(x**2))


def rosenbrock(x):
    return float((1 - x[0]) ** 2 + 100 * (x[1] - x[0] ** 2) ** 2)


def test_s1_sphere_and_reproducibility():
    a = ParticleSwarm(seed=0).minimize(sphere, [(-5, 5)] * 2)
    b = ParticleSwarm(seed=0).minimize(sphere, [(-5, 5)] * 2)
    assert a.fun < 1e-6
    assert a.fun == b.fun and np.array_equal(a.x, b.x)
    assert len(a.history) == 50 and list(a.history) == sorted(a.history, reverse=True)


def test_s2_rosenbrock():
    # 默认 50 代即进入 (1, 1) ± 0.05；无需增加迭代次数。
    r = ParticleSwarm(seed=0).minimize(rosenbrock, [(-2, 2)] * 2)
    assert r.x == pytest.approx([1.0, 1.0], abs=0.05)


def test_pso_rejects_bad_configuration():
    with pytest.raises(ValueError):
        ParticleSwarm(n_particles=1)
    with pytest.raises(ValueError):
        ParticleSwarm().minimize(sphere, [(1, 1)])
    worst = ParticleSwarm(n_iter=2).minimize(lambda x: float("nan"), [(0, 1)])
    assert worst.fun == np.inf


def _series(n=60, seed=0):
    rng = np.random.default_rng(seed)
    return np.abs(np.sin(np.arange(n) / 3) * 50 + rng.normal(0, 5, n)) + 10


def test_s3_normalisation_eq_654_not_clipped():
    data = from_intervals(_series(), unit="h")
    model = SVR()
    model.fit(data, default_fit_config())
    lo, hi = model.fit_result.params["scale_min"], model.fit_result.params["scale_max"]
    assert model.normalise(np.array([lo, hi])) == pytest.approx([0.1, 0.9])
    assert model.normalise(np.array([2 * hi]))[0] > 0.9  # 测试段可以超出 [0.1, 0.9]，不截断
    assert model.denormalise(model.normalise(np.array([3.0, 42.0]))) == pytest.approx([3.0, 42.0])
    assert model.fit_result.params["gamma"] == pytest.approx(1 / (2 * model.sigma**2))


def test_s4_s5_tuning_uses_training_only_and_is_reproducible():
    train = from_intervals(_series(40), unit="h")
    swarm = ParticleSwarm(n_particles=6, n_iter=5, seed=3)
    a = TimeSeriesTuner().swarm(SVR, SVR_SPACE, train, default_fit_config(), swarm)
    b = TimeSeriesTuner().swarm(SVR, SVR_SPACE, train, default_fit_config(), swarm)
    assert a.best == b.best and a.fitness == b.fitness
    assert (a.n_fit, a.n_validation) == (32, 8)
    assert len(a.trials) == 6 * 6  # 初始化 + 5 代，每代 6 个粒子
    assert all(0.1 <= t.params["C"] <= 1000 and 0.01 <= t.params["sigma"] <= 10 for t in a.trials)
    model = SVR(**a.best)
    model.fit(train, default_fit_config())
    p1 = model.predict_next(train).point
    model.fit(train, default_fit_config())
    assert model.predict_next(train).point == p1


def test_insufficient_and_flat_series_fail():
    assert (
        SVR(m=5).fit(from_intervals(np.arange(1.0, 15.0), unit="h"), default_fit_config()).status
        is FitStatus.FAILED
    )
    assert (
        SVR().fit(from_intervals(np.ones(30), unit="h"), default_fit_config()).status
        is FitStatus.FAILED
    )
    with pytest.raises(ValueError):
        SVR(C=0)


@pytest.mark.parametrize("name,n_train", [("sys1", 100), ("sys3", 25)])
def test_s6_real_data_runs(name, n_train):
    data = load_dataset(name)
    result = SVR().fit(
        from_failure_times(data.times[:n_train], unit=data.unit), default_fit_config()
    )
    assert result.status is FitStatus.OK
    assert result.params["n_support"] >= 1
