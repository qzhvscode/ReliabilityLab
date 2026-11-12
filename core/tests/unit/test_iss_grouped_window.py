"""Regression checks for grouped ISS observation windows."""

import numpy as np
import pytest
from scipy.optimize import minimize
from scipy.special import gammaln

from reliabilitylab.data.contracts import from_grouped
from reliabilitylab.models.base import FitStatus
from reliabilitylab.models.iss import ISS
from reliabilitylab.solvers import default_fit_config


def test_nonzero_grouped_origin_profiles_correct_observation_mass():
    """Compare the profiled fit against an independently written Poisson likelihood."""
    edges = np.arange(80.0, 169.0, 11.0)
    counts = np.array([2875, 3285, 3224, 2540, 1861, 1203, 717, 396])
    data = from_grouped(edges, counts, unit="days")
    problem = ISS().estimation_problem(data)
    params = problem.profile()
    a, b, beta = params
    e = np.exp(-b * edges)
    shape = (1 - e) / (1 + beta * e)
    assert a == pytest.approx(counts.sum() / (shape[-1] - shape[0]), rel=1e-11)

    def direct(z):
        a_, b_, beta_ = np.exp(z)
        exp_term = np.exp(-b_ * edges)
        cdf = (1 - exp_term) / (1 + beta_ * exp_term)
        mu = a_ * np.diff(cdf)
        if np.any(mu <= 0) or not np.all(np.isfinite(mu)):
            return np.inf
        return float(np.sum(mu - counts * np.log(mu) + gammaln(counts + 1)))

    independent = minimize(
        direct,
        np.log([22000, 0.055, 230]),
        method="Nelder-Mead",
        options={"maxiter": 5000, "xatol": 1e-10, "fatol": 1e-9},
    )
    assert independent.success
    assert direct(np.log(params)) == pytest.approx(independent.fun, abs=1e-5)
    assert params == pytest.approx(np.exp(independent.x), rel=2e-4)
    result = ISS().fit(data, default_fit_config())
    # A finite candidate must not be mislabeled NOT_IDENTIFIABLE. The solver may
    # still reject it as NOT_CONVERGED under its stricter gradient criterion.
    assert result.status in (FitStatus.OK, FitStatus.NOT_CONVERGED)
    assert result.log_lik == pytest.approx(-independent.fun, abs=1e-5)
