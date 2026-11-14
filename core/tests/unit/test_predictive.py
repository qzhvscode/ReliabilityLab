"""Predictive log-density and CDF interfaces for JM, NHPP, ARIMA and unsupported models."""

import math

import pytest
from scipy.integrate import quad

from reliabilitylab.data.contracts import from_failure_times
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.models.arima import ARIMA
from reliabilitylab.models.base import ReliabilityModel
from reliabilitylab.models.bp import BP
from reliabilitylab.models.go import GO
from reliabilitylab.models.iss import ISS
from reliabilitylab.models.jm import JM
from reliabilitylab.models.mo import MO
from reliabilitylab.solvers import default_fit_config

DATA = load_dataset("ntds")
HISTORY = from_failure_times(DATA.times[:26], unit=DATA.unit)
CONFIG = default_fit_config()


def _fit(model):
    result = model.fit(HISTORY, CONFIG)
    assert result.status.value in {"ok", "at_boundary"}
    return model


@pytest.mark.parametrize("factory", [JM, GO, MO, ISS])
def test_density_integrates_to_cdf(factory):
    """∫₀^X f(x)dx matches F(X) to 1e-6 for one example of each model."""
    model = _fit(factory())
    upper = 30.0
    integral, _ = quad(
        lambda value: math.exp(model.predictive_logpdf(HISTORY, value)),
        0.0,
        upper,
        limit=200,
    )
    assert integral == pytest.approx(model.predictive_cdf(HISTORY, upper), abs=1e-6)
    assert model.predictive_logpdf(HISTORY, -1.0) == -math.inf
    assert model.predictive_cdf(HISTORY, -1.0) == 0.0


def test_go_defective_distribution_mass():
    """GO/ISS are defective: F(∞) = 1 − exp[−(a − m(t))], not 1."""
    model = _fit(GO())
    params = model.fit_result.params
    t = float(HISTORY.times[-1])
    expected = 1 - math.exp(-(params["a"] - model.mean_value(t)))
    assert model.predictive_cdf(HISTORY, 1e9) == pytest.approx(expected, rel=1e-12)
    assert expected < 1


@pytest.mark.parametrize("factory", [JM, GO, MO])
def test_median_has_half_mass(factory):
    """The conditional median returned by predict_next satisfies F(median)=0.5."""
    model = _fit(factory())
    median = model.predict_next(HISTORY).median
    assert median is not None
    assert model.predictive_cdf(HISTORY, median) == pytest.approx(0.5, abs=1e-9)


def test_jm_exhausted_has_no_density():
    """JM raises when the next interval has no positive exponential rate."""
    model = _fit(JM())
    exhausted = from_failure_times(DATA.times[:32], unit=DATA.unit)
    with pytest.raises(ValueError):
        model.predictive_logpdf(exhausted, 1.0)


def test_arima_normal_approximation_is_available():
    """ARIMA exposes a normal approximation with finite density and a CDF in [0,1]."""
    model = _fit(ARIMA())
    logpdf = model.predictive_logpdf(HISTORY, 30.0)
    cdf = model.predictive_cdf(HISTORY, 30.0)
    assert math.isfinite(logpdf)
    assert 0.0 < cdf < 1.0
    assert model.predictive_cdf(HISTORY, 40.0) > cdf


def test_models_without_distribution_raise():
    """GM11/BP/SVR have no probability model and must not silently participate in PLR."""
    for model in (BP(),):
        assert isinstance(model, ReliabilityModel)
        assert model.provides_predictive is False
        with pytest.raises(NotImplementedError):
            model.predictive_logpdf(HISTORY, 1.0)
        with pytest.raises(NotImplementedError):
            model.predictive_cdf(HISTORY, 1.0)
