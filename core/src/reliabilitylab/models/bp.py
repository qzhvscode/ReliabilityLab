"""BP (multilayer perceptron) on sliding windows of failure intervals (textbook 6.3.1,
eqs. 6.28–6.35, pp.107–110; courseware P30–P33)."""

import warnings

import numpy as np

from reliabilitylab.models.base import EstimationIssue, FitConfig, FitStatus, ModelCard
from reliabilitylab.models.datadriven import (
    DataDrivenModel,
    InsufficientHistory,
    TrainOutcome,
    make_windows,
)


class BP(DataDrivenModel):
    """Three-layer feed-forward network: d inputs → k tanh units → 1 linear output.

    Inputs and target are mapped linearly to [−1, 1] with the *training* minimum and
    maximum (matching the tanh range); predictions are mapped back with the same values.
    """

    name = "BP"
    family = "ai"

    def __init__(
        self, d: int = 5, hidden: int = 10, seed: int | None = None, max_iter: int = 5000
    ) -> None:
        if d < 1 or hidden < 1 or max_iter < 1:
            raise ValueError("d, hidden and max_iter must be positive")
        self.d, self.hidden, self.seed, self.max_iter = d, hidden, seed, max_iter
        self._net = None
        self._lo = self._hi = 0.0

    def _scale(self, v: np.ndarray) -> np.ndarray:
        return 2 * (v - self._lo) / (self._hi - self._lo) - 1

    def _unscale(self, v: np.ndarray) -> np.ndarray:
        return (v + 1) * (self._hi - self._lo) / 2 + self._lo

    def _train(self, series: np.ndarray, config: FitConfig) -> TrainOutcome:
        from sklearn.exceptions import ConvergenceWarning
        from sklearn.neural_network import MLPRegressor

        if len(series) - self.d < 2 * self.d:
            raise EstimationIssue(
                FitStatus.FAILED,
                f"样本不足以训练 BP：{len(series) - self.d} 个窗口样本 < 2d = {2 * self.d}",
            )
        lo, hi = float(series.min()), float(series.max())
        if hi == lo:
            raise EstimationIssue(FitStatus.FAILED, "训练段间隔全部相同，无法归一化")
        self._lo, self._hi = lo, hi
        X, y = make_windows(series, self.d)
        seed = config.seed if self.seed is None else self.seed
        net = MLPRegressor(
            hidden_layer_sizes=(self.hidden,),
            activation="tanh",
            solver="lbfgs",
            max_iter=self.max_iter,
            random_state=seed,
        )
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            net.fit(self._scale(X), self._scale(y))
        self._net = net
        notes, status = [], FitStatus.OK
        if any(issubclass(w.category, ConvergenceWarning) for w in caught):
            status = FitStatus.NOT_CONVERGED
            notes.append(f"lbfgs 在 {self.max_iter} 次迭代内未收敛")
        params = {
            "d": float(self.d),
            "hidden": float(self.hidden),
            "seed": float(seed),
            "n_train": float(len(series)),
            "n_samples": float(len(y)),
            "scale_min": lo,
            "scale_max": hi,
            "n_iter": float(net.n_iter_),
            "train_loss": float(net.loss_),
        }
        return TrainOutcome(params, status, notes)

    def _one_step(self, series: np.ndarray) -> float:
        if len(series) < self.d:
            raise InsufficientHistory(f"BP 需要至少 {self.d} 个历史间隔")
        x = self._scale(np.asarray(series[-self.d :], dtype=float))[None, :]
        return float(self._unscale(self._net.predict(x))[0])

    def describe(self) -> ModelCard:
        """Describe the network structure and normalisation."""
        return ModelCard(
            self.name,
            "Back-propagation neural network (MLP)",
            "ai",
            ("前 d 个间隔决定下一个间隔", "训练段归一化到 [−1, 1]"),
            {
                "隐层": "y_j = tanh(Σ v_ij x_i)，激活函数见式6.28",
                "输出": "O = Σ w_j y_j（线性），式6.30",
                "误差": "E = ½Σ(d − O)²，式6.29–6.32",
            },
            {"d": "窗口宽度（输入节点数）", "hidden": "隐层节点数", "seed": "初始化种子"},
        )
