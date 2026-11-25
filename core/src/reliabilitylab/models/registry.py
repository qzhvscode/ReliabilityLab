"""Model registry shared by the orchestration and validation layers.

It lives in the model layer so that ``validation.recommend`` can look up
constructors without importing ``experiment`` (a top layer).
"""

from __future__ import annotations

from collections.abc import Callable

from reliabilitylab.models.arima import ARIMA
from reliabilitylab.models.bp import BP
from reliabilitylab.models.go import GO
from reliabilitylab.models.iss import ISS
from reliabilitylab.models.jm import JM
from reliabilitylab.models.mo import MO
from reliabilitylab.models.svr import SVR

_EXTRA: dict[str, Callable] = {}


def builtin_registry() -> dict:
    """Built-in model constructors; GM11 is included when installed."""
    registry = {"jm": JM, "go": GO, "mo": MO, "iss": ISS, "arima": ARIMA, "bp": BP, "svr": SVR}
    try:
        from reliabilitylab.models.gm11 import GM11
    except ModuleNotFoundError as exc:
        if exc.name != "reliabilitylab.models.gm11":
            raise
    else:
        registry["gm11"] = GM11
    return registry


def model_registry() -> dict:
    """Built-in models plus the admitted extensions registered in this process."""
    return {**builtin_registry(), **_EXTRA}


def register_model(key: str, factory: Callable) -> None:
    """Add an extension; the caller must have run the admission tests."""
    if key in builtin_registry():
        raise ValueError(f"{key} 是内置模型的名称")
    _EXTRA[key] = factory


def unregister_model(key: str) -> None:
    """Remove an extension; unknown keys are ignored."""
    _EXTRA.pop(key, None)


__all__ = ["builtin_registry", "model_registry", "register_model", "unregister_model"]
