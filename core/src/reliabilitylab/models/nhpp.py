"""Shared NHPP prediction and reliability operations."""

import math
from abc import abstractmethod
from dataclasses import replace

from reliabilitylab.data.contracts import EventData, GroupedData
from reliabilitylab.models.base import (
    FitConfig,
    FitStatus,
    IntervalForecast,
    PredStatus,
    ReliabilityModel,
)


class NHPP(ReliabilityModel):
    """NHPP model with frozen-parameter expectation-path forecasts."""

    family = "classical"
    provides_predictive = True

    def fit(self, data: EventData | GroupedData, config: FitConfig):
        """Fit and retain the observed count only on success."""
        result = super().fit(data, config)
        self._n = (
            (data.n if isinstance(data, EventData) else int(data.counts.sum()))
            if result.status is FitStatus.OK
            else 0
        )
        return result

    def _prediction_ready(self) -> bool:
        """Whether the fitted parameter estimate permits prediction."""
        return self.fit_result is not None and self.fit_result.status is FitStatus.OK

    def _params(self):
        if not self._prediction_ready():
            raise ValueError("model not fitted")
        return self.fit_result.params

    @abstractmethod
    def inverse_mean(self, count: float) -> float | None:
        """Invert the model mean function, or return None outside its range."""

    def reliability(self, delta: float, t: float) -> float:
        """Conditional NHPP no-failure probability exp(-(m(t+delta)-m(t)))."""
        if delta < 0 or t < 0:
            raise ValueError("times must be nonnegative")
        return math.exp(-(self.mean_value(t + delta) - self.mean_value(t)))

    def predict(self, steps: int) -> list[IntervalForecast]:
        """Frozen-parameter mean-function inverse-path interval predictions."""
        if steps < 0:
            raise ValueError("steps must be nonnegative")
        n = getattr(self, "_n", 0)
        out = []
        for k in range(1, steps + 1):
            if not self._prediction_ready():
                out.append(IntervalForecast(n + k, None, None, PredStatus.NOT_FITTED))
                continue
            try:
                a = self.inverse_mean(n + k - 1)
                b = self.inverse_mean(n + k)
            except OverflowError as exc:
                out.append(IntervalForecast(n + k, None, None, PredStatus.FAILED, reason=str(exc)))
                continue
            if a is None or b is None:
                out.append(IntervalForecast(n + k, None, None, PredStatus.NO_FINITE_MEDIAN))
            else:
                out.append(IntervalForecast(n + k, b - a, None, PredStatus.OK))
        return [replace(item, basis="expected_path", point=item.median) for item in out]

    def predict_next(self, history: EventData) -> IntervalForecast:
        """Conditional median by m(t+x)-m(t)=ln(2)."""
        index = history.n + 1
        if not self._prediction_ready():
            return IntervalForecast(index, None, None, PredStatus.NOT_FITTED)
        t = float(history.times[-1])
        try:
            future = self.inverse_mean(self.mean_value(t) + math.log(2))
        except OverflowError as exc:
            return IntervalForecast(index, None, None, PredStatus.FAILED, reason=str(exc))
        if future is None:
            return IntervalForecast(index, None, None, PredStatus.NO_FINITE_MEDIAN)
        median = future - t
        return IntervalForecast(
            index, median, self._conditional_mean(t), PredStatus.OK, point=median
        )

    def _predictive_window(self, history: EventData, x: float) -> tuple[float, float, float]:
        """Return ``t``, ``m(t)`` and ``m(t+x)``; bounded models keep the deficit mass."""
        if not isinstance(history, EventData):
            raise ValueError("predictive distribution requires event history")
        if not self._prediction_ready():
            raise ValueError("model not fitted")
        t = float(history.times[-1])
        return t, self.mean_value(t), self.mean_value(t + x)

    def predictive_logpdf(self, history: EventData, x: float) -> float:
        """NHPP next-interval density λ(t+x) exp[−(m(t+x)−m(t))] (textbook 5.4)."""
        if x < 0:
            return -math.inf
        t, start, end = self._predictive_window(history, x)
        intensity = self.intensity(t + x)
        if intensity <= 0:
            return -math.inf
        return math.log(intensity) - (end - start)

    def predictive_cdf(self, history: EventData, x: float) -> float:
        """NHPP next-interval CDF; bounded models are defective, not renormalised."""
        if x <= 0:
            return 0.0
        _, start, end = self._predictive_window(history, x)
        return -math.expm1(-(end - start))

    def _conditional_mean(self, t: float) -> float | None:
        return None
