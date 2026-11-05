"""ε-SVR with an RBF kernel on sliding windows of failure intervals (textbook 6.3.2,
eqs. 6.36–6.57, pp.111–117; courseware P34–P38)."""

import math

import numpy as np

from reliabilitylab.models.base import EstimationIssue, FitConfig, FitStatus, ModelCard
from reliabilitylab.models.datadriven import (
    DataDrivenModel,
    InsufficientHistory,
    TrainOutcome,
    make_windows,
)


class SVR(DataDrivenModel):
    """ε-insensitive support vector regression, K(x, x′) = exp(−‖x − x′‖² / (2σ²)) (eq. 6.52).

    scikit-learn writes the same kernel as exp(−γ‖x − x′‖²), hence γ = 1 / (2σ²).
    Values are mapped to [0.1, 0.9] with the *training* minimum and maximum (eq. 6.54) and
    mapped back afterwards (eq. 6.57).
    """

    name = "SVR"
    family = "ai"

    def __init__(self, m: int = 5, C: float = 10.0, sigma: float = 1.0, epsilon: float = 0.01):
        if m < 1 or C <= 0 or sigma <= 0 or epsilon < 0:
            raise ValueError("m, C, sigma must be positive and epsilon nonnegative")
        self.m, self.C, self.sigma, self.epsilon = m, C, sigma, epsilon
        self._svr = None
        self._lo = self._hi = 0.0

    def normalise(self, v: np.ndarray) -> np.ndarray:
        """Eq. 6.54: t′ = 0.8(t − t_min)/(t_max − t_min) + 0.1 (training min/max)."""
        return 0.8 * (np.asarray(v, float) - self._lo) / (self._hi - self._lo) + 0.1

    def denormalise(self, v: np.ndarray) -> np.ndarray:
        """Eq. 6.57: t = (t′ − 0.1)(t_max − t_min)/0.8 + t_min."""
        return (np.asarray(v, float) - 0.1) * (self._hi - self._lo) / 0.8 + self._lo

    def _train(self, series: np.ndarray, config: FitConfig) -> TrainOutcome:
        from sklearn.svm import SVR as SkSVR

        if len(series) - self.m < 2 * self.m:
            raise EstimationIssue(
                FitStatus.FAILED,
                f"样本不足以训练 SVR：{len(series) - self.m} 个窗口样本 < 2m = {2 * self.m}",
            )
        lo, hi = float(series.min()), float(series.max())
        if hi == lo:
            raise EstimationIssue(FitStatus.FAILED, "训练段间隔全部相同，无法归一化")
        self._lo, self._hi = lo, hi
        X, y = make_windows(series, self.m)
        gamma = 1.0 / (2 * self.sigma**2)
        svr = SkSVR(kernel="rbf", C=self.C, epsilon=self.epsilon, gamma=gamma)
        svr.fit(self.normalise(X), self.normalise(y))
        self._svr = svr
        params = {
            "m": float(self.m),
            "C": float(self.C),
            "sigma": float(self.sigma),
            "gamma": gamma,
            "epsilon": float(self.epsilon),
            "n_train": float(len(series)),
            "n_samples": float(len(y)),
            "n_support": float(len(svr.support_)),
            "scale_min": lo,
            "scale_max": hi,
        }
        return TrainOutcome(params)

    def _one_step(self, series: np.ndarray) -> float:
        if len(series) < self.m:
            raise InsufficientHistory(f"SVR 需要至少 {self.m} 个历史间隔")
        x = self.normalise(np.asarray(series[-self.m :], dtype=float))[None, :]
        value = float(self.denormalise(self._svr.predict(x))[0])
        return value if math.isfinite(value) else math.nan

    def describe(self) -> ModelCard:
        """Describe the kernel, normalisation and tuned parameters."""
        return ModelCard(
            self.name,
            "ε-Support Vector Regression (RBF kernel)",
            "ai",
            ("前 m 个间隔决定下一个间隔", "训练段归一化到 [0.1, 0.9]（式6.54）"),
            {
                "损失": "ε-不敏感损失，式6.43",
                "对偶": "max Σy(α^U−α^L) − εΣ(α^U+α^L) − ½ΣΣ(…)K，式6.45",
                "核": "K = exp(−‖x−x′‖²/(2σ²))，式6.52",
                "回归式": "f(x) = Σ(α^U−α^L)K(x_i, x) + b，式6.51",
            },
            {"m": "窗口宽度", "C": "惩罚因子", "sigma": "核宽度 σ", "epsilon": "不敏感带宽 ε"},
        )
