"""Diagnostics from the actual classical fit and the GM training window."""

import math

from reliabilitylab.data.contracts import EventData, GroupedData, from_failure_times
from reliabilitylab.models.base import FitConfig, FitStatus
from reliabilitylab.models.gm11 import gm11_steps
from reliabilitylab.models.go import GO
from reliabilitylab.models.iss import ISS
from reliabilitylab.models.jm import JM
from reliabilitylab.models.mo import MO
from reliabilitylab.solvers.mle import MLESolver

TRACE_MODELS = ("go", "jm", "mo", "iss")


class TraceError(ValueError):
    """A requested trace or window does not apply to the available observations."""

    def __init__(self, code: str, message: str, field: str) -> None:
        super().__init__(message)
        self.code = code
        self.field = field


def training_data(data: EventData | GroupedData, n_train: int | None):
    """Use the same uncensored training prefix as a holdout fit."""
    if n_train is None:
        return data
    if not isinstance(data, EventData):
        raise TraceError("event_data_required", "训练前缀需要事件数据", "n_train")
    if not 1 <= n_train <= data.n:
        raise TraceError("invalid_n_train", "训练长度超出事件序列", "n_train")
    return from_failure_times(data.times[:n_train], unit=data.unit)


def solver_trace(data: EventData | GroupedData, model_key: str) -> dict:
    """Capture opt-in solver iterations and the actual model outcome."""
    if model_key not in TRACE_MODELS:
        raise TraceError("unsupported_model", "只支持 GO、JM、MO、ISS", "model")
    if model_key in ("jm", "mo") and not isinstance(data, EventData):
        raise TraceError("event_data_required", "此模型需要事件数据", "model")

    class TracedMLE(MLESolver):
        path = ()

        def solve(self, problem):
            solved = super().solve(problem)
            self.path = solved.path
            return solved

    factory = {"go": GO, "jm": JM, "mo": MO, "iss": lambda: ISS(record_path=True)}[model_key]
    param_names = {
        "go": ("a", "b"),
        "jm": ("N0", "phi"),
        "mo": ("lambda0", "theta"),
        "iss": ("a", "b", "beta"),
    }[model_key]
    model = factory()
    solver = TracedMLE(record_path=True)
    fit = model.fit(data, FitConfig(solver))
    profile = model.profile_path if isinstance(model, ISS) else ()
    attempts = []
    for stage, paths in (("profile", profile), ("confirmation", solver.path)):
        for path in paths:
            attempts.append(
                {
                    "stage": stage,
                    "selected": path.selected,
                    "n_iter": path.n_iter,
                    "message": path.message,
                    "points": [
                        {
                            "x": [v if math.isfinite(v) else None for v in point.x],
                            "fun": point.fun if math.isfinite(point.fun) else None,
                        }
                        for point in path.points
                    ],
                }
            )
    selected_start = next((i for i, item in enumerate(attempts) if item["selected"]), None)
    return {
        "model": model_key,
        "status": fit.status.value,
        "warnings": fit.warnings,
        "param_names": param_names,
        "n_obs": fit.n_obs,
        "params": fit.params if fit.status is FitStatus.OK else None,
        "selected_start": selected_start,
        "attempts": attempts,
        "sampling": "none",
    }


def gm_window(data: EventData | GroupedData, m: int):
    """Return the actual GM fit stages or a specific validation error."""
    if not isinstance(data, EventData):
        raise TraceError("event_data_required", "灰色模型分步需要事件数据", "dataset")
    if not 4 <= m <= data.n:
        raise TraceError("invalid_window", "窗口至少四点且不得超过训练长度", "m")
    try:
        return gm11_steps(data, m=m)
    except (ValueError, FloatingPointError, ArithmeticError) as exc:
        raise TraceError("gm11_fit_failed", str(exc), "m") from exc
