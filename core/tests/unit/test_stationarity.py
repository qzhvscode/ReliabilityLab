import math

import numpy as np
import pytest

from reliabilitylab.data.stationarity import adf_test, runs_test


def test_runs_test_hand_calculation():
    # 中位数 4.5；符号序列 − − − + − + + +，共 4 个游程，n₁ = n₂ = 4。
    # E[R] = 2·4·4/8 + 1 = 5；Var[R] = 2·16·(32 − 8)/(64·7) = 768/448；
    # Z = (4 − 5)/√(768/448) = −0.7638。
    r = runs_test([1, 3, 2, 5, 4, 6, 8, 7])
    assert (r.runs, r.n_above, r.n_below) == (4, 4, 4)
    assert r.z == pytest.approx(-1 / math.sqrt(768 / 448))
    assert r.stationary


def test_runs_test_detects_trend_and_rejects_degenerate_input():
    assert not runs_test(np.arange(40.0)).stationary  # 前一半全在中位数下方：仅 2 个游程
    with pytest.raises(ValueError):
        runs_test([1, 1, 1, 2])
    with pytest.raises(ValueError):
        runs_test([1.0, np.nan, 2.0, 3.0, 4.0])


def test_adf_separates_stationary_from_random_walk():
    rng = np.random.default_rng(0)
    noise = rng.normal(size=300)
    assert adf_test(noise).stationary
    assert not adf_test(np.cumsum(noise)).stationary
    with pytest.raises(ValueError):
        adf_test([1.0, 2.0, 3.0])
    with pytest.raises(ValueError):
        adf_test(np.ones(20))
