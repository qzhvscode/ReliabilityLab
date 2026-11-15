"""Model registry shared by the orchestration and validation layers.

It lives in the model layer so that ``validation.recommend`` can look up
constructors without importing ``experiment`` (a top layer).
"""

from __future__ import annotations

from reliabilitylab.models.arima import ARIMA
from reliabilitylab.models.bp import BP
from reliabilitylab.models.go import GO
from reliabilitylab.models.iss import ISS
from reliabilitylab.models.jm import JM
from reliabilitylab.models.mo import MO
from reliabilitylab.models.svr import SVR


def model_registry() -> dict:
    """Return registered model constructors; GM11 is included when installed."""
    registry = {"jm": JM, "go": GO, "mo": MO, "iss": ISS, "arima": ARIMA, "bp": BP, "svr": SVR}
    try:
        from reliabilitylab.models.gm11 import GM11
    except ModuleNotFoundError as exc:
        if exc.name != "reliabilitylab.models.gm11":
            raise
    else:
        registry["gm11"] = GM11
    return registry


__all__ = ["model_registry"]
