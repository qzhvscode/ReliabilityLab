"""Reusable maximum likelihood solver using SciPy."""

import numpy as np
from scipy.optimize import minimize

from reliabilitylab.models.base import EstimationProblem, FitConfig, SolverResult


class MLESolver:
    """Multi-start bounded MLE; gradients and bounds are checked explicitly."""

    def __init__(
        self, method: str = "L-BFGS-B", n_starts: int = 5, seed: int = 0, gradient_tol: float = 1e-5
    ) -> None:
        if n_starts < 1 or gradient_tol <= 0:
            raise ValueError("n_starts and gradient_tol must be positive")
        self.method, self.n_starts, self.seed, self.gradient_tol = (
            method,
            n_starts,
            seed,
            gradient_tol,
        )

    def solve(self, problem: EstimationProblem) -> SolverResult:
        """Optimize the negative likelihood, returning raw parameters and diagnostics."""
        x0 = np.asarray(problem.x0, dtype=float)
        if x0.ndim != 1 or len(x0) != len(problem.param_names) or len(x0) != len(problem.bounds):
            raise ValueError("parameter dimensions do not match")
        if not np.all(np.isfinite(x0)) or problem.transform not in ("log", "none"):
            raise ValueError("invalid initial parameters or transform")
        bounds = np.asarray(problem.bounds, dtype=float)
        if np.any(np.isnan(bounds)) or np.any(bounds[:, 0] >= bounds[:, 1]):
            raise ValueError("invalid bounds")
        if np.any(x0 < bounds[:, 0]) or np.any(x0 > bounds[:, 1]):
            raise ValueError("initial parameters outside bounds")
        if problem.transform == "log":
            if np.any(x0 <= 0) or np.any(bounds[:, 1] <= 0):
                raise ValueError("log transform requires positive parameters")
            transformed_bounds = [
                (np.log(lo) if lo > 0 else -np.inf, np.log(hi) if np.isfinite(hi) else np.inf)
                for lo, hi in bounds
            ]
            encode = np.log
            decode = np.exp
        else:
            transformed_bounds = list(map(tuple, bounds))
            encode = decode = lambda x: x

        def objective(z):
            # Reject unrepresentable optimizer candidates; do not clip parameter values.
            with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                raw = decode(z)
                if not np.all(np.isfinite(raw)):
                    return np.inf
                value = float(problem.neg_log_lik(raw))
            return value if np.isfinite(value) else np.inf

        rng = np.random.default_rng(self.seed)
        if problem.profile is not None:
            start = np.asarray(problem.profile(), dtype=float)
            if (
                start.shape != x0.shape
                or not np.all(np.isfinite(start))
                or np.any(start < bounds[:, 0])
                or np.any(start > bounds[:, 1])
                or (problem.transform == "log" and np.any(start <= 0))
            ):
                raise ValueError("invalid profile solution")
            starts = [encode(start)]
        else:
            center = encode(x0)
            starts = [center] + [
                center + rng.normal(0, 0.5, size=len(x0)) for _ in range(self.n_starts - 1)
            ]
        # SciPy's finite differences may evaluate inf - inf at rejected points.
        # Keep handling local to optimization; nonfinite objectives remain +inf.
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            results = [
                minimize(
                    objective,
                    z,
                    method=self.method,
                    jac="3-point",
                    bounds=transformed_bounds,
                    options={
                        "ftol": 1e-14,
                        "gtol": min(self.gradient_tol * 0.1, 1e-7),
                        "maxiter": 10000,
                    },
                )
                for z in starts
            ]
        finite = [r for r in results if np.isfinite(r.fun) and np.all(np.isfinite(r.x))]
        if not finite:
            raise ValueError("all optimization attempts failed")
        best = min(finite, key=lambda r: r.fun)
        x = decode(best.x)
        at_boundary = any(
            (np.isfinite(lo) and abs(v - lo) <= 1e-6 * max(1, abs(lo)))
            or (np.isfinite(hi) and abs(v - hi) <= 1e-6 * max(1, abs(hi)))
            for v, (lo, hi) in zip(x, bounds, strict=True)
        )
        grad = np.asarray(getattr(best, "jac", [np.inf]), dtype=float)
        projected = grad.copy()
        for i, (lo, hi) in enumerate(transformed_bounds):
            if (np.isfinite(lo) and best.x[i] <= lo + 1e-8 and grad[i] > 0) or (
                np.isfinite(hi) and best.x[i] >= hi - 1e-8 and grad[i] < 0
            ):
                projected[i] = 0.0
        stationary = bool(
            np.all(np.isfinite(projected)) and np.linalg.norm(projected) < self.gradient_tol
        )
        message = str(best.message)
        abnormal_stationary = message.upper().startswith("ABNORMAL") and stationary
        converged = bool(stationary and (best.success or abnormal_stationary))
        if abnormal_stationary and not best.success:
            message += "; accepted as stationary: projected gradient below tolerance"
        return SolverResult(
            x,
            float(best.fun),
            converged,
            int(best.nit),
            at_boundary,
            message,
            self.method,
        )


def default_fit_config(seed: int = 0) -> FitConfig:
    """Return default MLE configuration without coupling model code to solvers."""
    return FitConfig(solver=MLESolver(seed=seed), seed=seed)
