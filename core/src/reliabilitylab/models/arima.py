"""ARIMA(p, d, q) on failure intervals (textbook 6.2.1, eqs. 6.7–6.16, pp.101–104).

Four steps as in courseware P43: stationarity test → identification → estimation with
AIC order selection → diagnostic checks. Implemented with statsmodels (courseware P48).
"""

import math
import warnings
from dataclasses import dataclass

import numpy as np

from reliabilitylab.data.contracts import EventData
from reliabilitylab.data.stationarity import adf_test, runs_test
from reliabilitylab.models.base import (
    EstimationIssue,
    FitConfig,
    FitStatus,
    IntervalForecast,
    ModelCard,
)
from reliabilitylab.models.datadriven import DataDrivenModel, TrainOutcome


@dataclass(frozen=True)
class Candidate:
    """One fitted (p, d, q) in the order-selection grid."""

    p: int
    q: int
    aic: float
    bic: float
    converged: bool


def _select_best(
    candidates: list[Candidate],
) -> tuple[Candidate, Candidate, bool]:
    """Pick orders by AIC/BIC, but never let a non-converged fit win over a converged one.

    AIC is only comparable between fits that actually reached a maximum; letting the
    smallest AIC win regardless of convergence is what made the same series converge
    on Windows and not on Linux. Returns ``(best_by_aic, best_by_bic, any_converged)``.
    """
    converged = [item for item in candidates if item.converged]
    pool = converged or candidates
    best = min(pool, key=lambda item: item.aic)
    by_bic = min(pool, key=lambda item: item.bic)
    return best, by_bic, bool(converged)


class ARIMA(DataDrivenModel):
    """ARIMA on the interval series with ADF/runs stationarity and AIC order selection."""

    name = "ARIMA"
    family = "timeseries"
    provides_predictive = True

    def __init__(
        self,
        max_p: int = 3,
        max_q: int = 3,
        max_d: int = 2,
        order: tuple[int, int, int] | None = None,
    ) -> None:
        if order is not None and (
            len(order) != 3 or any(not isinstance(x, int) or x < 0 for x in order)
        ):
            raise ValueError("order must contain three nonnegative integers")
        self.order = order
        self.max_p, self.max_q, self.max_d = max_p, max_q, max_d
        self.candidates: tuple[Candidate, ...] = ()
        self.acf: np.ndarray | None = None
        self.pacf: np.ndarray | None = None
        self._results = None
        self._last_applied: tuple[bytes, object] | None = None

    def _choose_d(self, series: np.ndarray, notes: list[str]) -> tuple[int, float, float]:
        """Smallest d whose differenced series rejects a unit root (ADF p < 0.05)."""
        for d in range(self.max_d + 1):
            x = np.diff(series, n=d)
            adf = adf_test(x)
            if adf.stationary:
                return d, adf.p_value, runs_test(x).z
        notes.append(f"d ≤ {self.max_d} 时 ADF 均未拒绝单位根，按 d = {self.max_d} 建模")
        x = np.diff(series, n=self.max_d)
        return self.max_d, adf_test(x).p_value, runs_test(x).z

    def _fit_order(self, series: np.ndarray, p: int, d: int, q: int):
        """Fit one order; return (results, converged) — warnings are recorded, not hidden.

        The default quasi-Newton optimiser occasionally reports ``ConvergenceWarning``
        on near-deterministic interval series (geometric decay is the typical case),
        and the verdict then differs between platforms. Retry those fits with the
        Nelder-Mead simplex, which is slower but far more forgiving on flat ridges.
        """
        from statsmodels.tools.sm_exceptions import ConvergenceWarning
        from statsmodels.tsa.arima.model import ARIMA as SmARIMA

        def fitted(method: str | None):
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                model = SmARIMA(series, order=(p, d, q), trend="c" if d == 0 else "n")
                if method is None:
                    results = model.fit()
                else:
                    results = model.fit(method=method)
            converged = not any(issubclass(w.category, ConvergenceWarning) for w in caught)
            return results, converged

        results, converged = fitted(None)
        if not converged:
            retry, retry_ok = fitted("nm")
            if retry_ok and math.isfinite(retry.aic):
                return retry, True
        return results, converged

    def _train(self, series: np.ndarray, config: FitConfig) -> TrainOutcome:
        from statsmodels.stats.diagnostic import acorr_ljungbox
        from statsmodels.tsa.stattools import acf, pacf

        if len(series) < 20:
            raise EstimationIssue(FitStatus.FAILED, "ARIMA 至少需要 20 个间隔")
        notes: list[str] = []
        if self.order is None:
            d, adf_p, runs_z = self._choose_d(series, notes)
        else:
            d = self.order[1]
            adf_p, runs_z = math.nan, math.nan
        diffed = np.diff(series, n=d)
        nlags = min(15, len(diffed) // 2 - 1)
        self.acf = acf(diffed, nlags=nlags)
        self.pacf = pacf(diffed, nlags=nlags)

        fitted, candidates = {}, []
        p_values = range(self.max_p + 1) if self.order is None else (self.order[0],)
        q_values = range(self.max_q + 1) if self.order is None else (self.order[2],)
        for p in p_values:
            for q in q_values:
                try:
                    res, ok = self._fit_order(series, p, d, q)
                except (ValueError, np.linalg.LinAlgError):
                    continue
                if not (math.isfinite(res.aic) and math.isfinite(res.bic)):
                    continue
                fitted[(p, q)] = (res, ok)
                candidates.append(Candidate(p, q, float(res.aic), float(res.bic), ok))
        if not candidates:
            raise EstimationIssue(FitStatus.FAILED, "所有 (p, q) 组合均拟合失败")
        self.candidates = tuple(sorted(candidates, key=lambda c: c.aic))
        best, by_bic, any_converged = _select_best(candidates)
        if not any_converged:
            notes.append("所有 (p, q) 均未收敛，仍按 AIC 取最小值，状态记为未收敛")
        if (by_bic.p, by_bic.q) != (best.p, best.q):
            notes.append(
                f"AIC 选 ({best.p},{d},{best.q})，SC 选 ({by_bic.p},{d},{by_bic.q})；按 AIC"
            )
        res, converged = fitted[(best.p, best.q)]
        self._results = res
        self._last_applied = None

        ar_ok = bool(np.all(np.abs(res.arroots) > 1)) if best.p else True
        ma_ok = bool(np.all(np.abs(res.maroots) > 1)) if best.q else True
        if not ar_ok:
            notes.append("AR 特征根不全在单位圆外：模型不平稳")
        if not ma_ok:
            notes.append("MA 特征根不全在单位圆外：模型不可逆")
        lags = max(1, min(10, len(series) // 5))
        lb_p = float(acorr_ljungbox(res.resid[d:], lags=[lags])["lb_pvalue"].iloc[0])
        if lb_p < 0.05:
            notes.append(f"残差非白噪声（Ljung–Box 滞后 {lags}，p = {lb_p:.3g}）")

        params = {
            "p": float(best.p),
            "d": float(d),
            "q": float(best.q),
            "aic": best.aic,
            "bic": best.bic,
            "adf_p": adf_p,
            "runs_z": runs_z,
            "ljungbox_p": lb_p,
            "n_train": float(len(series)),
        }
        params.update(
            {f"coef_{k}": float(v) for k, v in zip(res.param_names, res.params, strict=True)}
        )
        status = FitStatus.OK
        if not converged:
            status = FitStatus.NOT_CONVERGED
            notes.append(
                f"ARIMA({best.p},{d},{best.q}) 优化未收敛（statsmodels ConvergenceWarning）"
            )
        return TrainOutcome(params, status, notes, float(res.llf), float(res.aic))

    def _apply(self, series: np.ndarray):
        """Filter a history with frozen parameters, reusing the last identical series."""
        values = np.asarray(series, dtype=float)
        key = values.tobytes()
        if self._last_applied is not None and self._last_applied[0] == key:
            return self._last_applied[1]
        applied = self._results.apply(values, refit=False)
        self._last_applied = (key, applied)
        return applied

    def _one_step(self, series: np.ndarray) -> float:
        """Filter the given history with the frozen parameters, then forecast one step."""
        return float(self._apply(series).forecast(1)[0])

    def _predictive_normal(self, history: EventData) -> tuple[float, float]:
        """One-step normal approximation: mean and standard deviation from statsmodels."""
        if not self._ready():
            raise ValueError("model not fitted")
        if not isinstance(history, EventData):
            raise ValueError("predictive distribution requires event history")
        applied = self._apply(np.asarray(history.intervals, dtype=float))
        forecast = applied.get_forecast(1)
        mean = float(np.asarray(forecast.predicted_mean)[0])
        # statsmodels 0.14 exposes var_pred_mean only; add sigma2 for the new observation.
        variance = getattr(forecast, "var_pred", None)
        if variance is not None:
            variance = float(np.asarray(variance)[0])
        else:
            params = dict(
                zip(
                    self._results.param_names,
                    np.asarray(self._results.params),
                    strict=True,
                )
            )
            variance = float(np.asarray(forecast.var_pred_mean)[0]) + float(params["sigma2"])
        if not (math.isfinite(mean) and math.isfinite(variance) and variance > 0):
            raise ValueError("ARIMA predictive variance is not positive and finite")
        return mean, math.sqrt(variance)

    def predictive_logpdf(self, history: EventData, x: float) -> float:
        """Normal-approximation log density of the next interval (see ARIMA model-spec)."""
        from scipy.stats import norm

        mean, sd = self._predictive_normal(history)
        return float(norm.logpdf(x, loc=mean, scale=sd))

    def predictive_cdf(self, history: EventData, x: float) -> float:
        """Normal-approximation CDF of the next interval."""
        from scipy.stats import norm

        mean, sd = self._predictive_normal(history)
        return float(norm.cdf(x, loc=mean, scale=sd))

    def predict(self, steps: int) -> list[IntervalForecast]:
        """Multi-step forecast from the training series (statsmodels ``forecast``)."""
        if steps < 0:
            raise ValueError("steps must be nonnegative")
        if not self._ready() or steps == 0:
            return super().predict(steps)
        values = self._results.forecast(steps)
        n = len(self._train_series)
        return [self._forecast(n + k, float(v), "recursive_point") for k, v in enumerate(values, 1)]

    def describe(self) -> ModelCard:
        """Describe ARIMA and the order-selection procedure."""
        return ModelCard(
            self.name,
            "Autoregressive Integrated Moving Average (Box–Jenkins)",
            "timeseries",
            ("d 阶差分后序列平稳", "残差为白噪声", "按时间顺序，不打乱"),
            {
                "一般形式": "X_t = Σφ_i X_{t−i} + ε_t − Σθ_j ε_{t−j}，式6.7",
                "定阶": "p, q ∈ {0..3} 中 AIC 最小，同时报告 SC",
            },
            {"p": "自回归阶数", "d": "差分次数", "q": "移动平均阶数"},
        )
