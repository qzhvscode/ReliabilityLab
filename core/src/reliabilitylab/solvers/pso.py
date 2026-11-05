"""Particle swarm optimisation (textbook 6.3.2, eq. 6.56, fig. 6.12; Kennedy & Eberhart 1995)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class SwarmResult:
    """Best position, its value, best value per iteration, and iterations run."""

    x: np.ndarray
    fun: float
    history: tuple[float, ...]
    n_iter: int


class ParticleSwarm:
    """Global-best PSO: vᵢ ← w·vᵢ + c₁r₁(pbestᵢ − xᵢ) + c₂r₂(gbest − xᵢ); xᵢ ← xᵢ + vᵢ.

    c₁ = c₂ = 2 follow the textbook (eq. 6.56); the textbook gives no inertia weight, so
    w = 0.7 is used (within the 0.4–0.9 range recommended by Shi & Eberhart, 1998).
    Velocities are limited to ``v_max_fraction`` of each search interval. A particle that
    leaves the box is placed back on the boundary: this constrains the *search*, it does not
    alter any model output.
    """

    def __init__(
        self,
        n_particles: int = 20,
        n_iter: int = 50,
        w: float = 0.7,
        c1: float = 2.0,
        c2: float = 2.0,
        v_max_fraction: float = 0.2,
        seed: int = 0,
    ) -> None:
        if n_particles < 2 or n_iter < 1 or not 0 < v_max_fraction <= 1:
            raise ValueError("invalid swarm configuration")
        self.n_particles, self.n_iter = n_particles, n_iter
        self.w, self.c1, self.c2 = w, c1, c2
        self.v_max_fraction, self.seed = v_max_fraction, seed

    def minimize(
        self, f: Callable[[np.ndarray], float], bounds: Sequence[tuple[float, float]]
    ) -> SwarmResult:
        """Minimise ``f`` over the box ``bounds``; non-finite values count as +inf."""
        lo = np.array([b[0] for b in bounds], dtype=float)
        hi = np.array([b[1] for b in bounds], dtype=float)
        if lo.shape != hi.shape or np.any(~np.isfinite(lo)) or np.any(hi <= lo):
            raise ValueError("bounds must be finite with lower < upper")
        rng = np.random.default_rng(self.seed)
        dim = len(lo)
        v_max = self.v_max_fraction * (hi - lo)

        def value(x: np.ndarray) -> float:
            y = float(f(x))
            return y if np.isfinite(y) else np.inf

        x = lo + rng.random((self.n_particles, dim)) * (hi - lo)
        v = rng.uniform(-v_max, v_max, (self.n_particles, dim))
        pbest = x.copy()
        pbest_val = np.array([value(p) for p in x])
        g = int(np.argmin(pbest_val))
        gbest, gbest_val = pbest[g].copy(), float(pbest_val[g])
        history = []
        for _ in range(self.n_iter):
            r1 = rng.random((self.n_particles, dim))
            r2 = rng.random((self.n_particles, dim))
            v = self.w * v + self.c1 * r1 * (pbest - x) + self.c2 * r2 * (gbest - x)
            v = np.clip(v, -v_max, v_max)
            x = np.clip(x + v, lo, hi)
            vals = np.array([value(p) for p in x])
            better = vals < pbest_val
            pbest[better], pbest_val[better] = x[better], vals[better]
            g = int(np.argmin(pbest_val))
            if pbest_val[g] < gbest_val:
                gbest, gbest_val = pbest[g].copy(), float(pbest_val[g])
            history.append(gbest_val)
        return SwarmResult(gbest, gbest_val, tuple(history), self.n_iter)
