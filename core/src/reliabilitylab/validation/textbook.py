"""Explicitly labelled, in-sample textbook reproduction."""

from dataclasses import dataclass

from reliabilitylab.data.contracts import EventData, from_failure_times
from reliabilitylab.data.registry import load_dataset
from reliabilitylab.models.base import FitConfig, FitStatus
from reliabilitylab.models.jm import JM
from reliabilitylab.validation.metrics import compute_metrics


@dataclass(frozen=True)
class TextbookResult:
    """Textbook values and in-sample reproduction, never a holdout ranking."""

    calculated: tuple[float, ...]
    reference: tuple[float, ...]
    ae: float
    leakage: bool = True
    note: str = "教材口径：被预测点参与了拟合，仅用于复现核对，不作为模型优劣依据"


def replicate_table_6_4(config: FitConfig) -> TextbookResult:
    """Reproduce JM; GO and MO cannot be fully reproduced (MO may be misaligned)."""
    data = load_dataset("ntds")
    if not isinstance(data, EventData):
        raise ValueError("NTDS must contain events")
    model = JM()
    fit = model.fit(from_failure_times(data.times[:31], unit=data.unit), config)
    if fit.status is not FitStatus.OK:
        raise RuntimeError(f"JM textbook fit failed: {fit.status}: {fit.warnings}")
    n, phi = fit.params["N0"], fit.params["phi"]
    values = tuple(1 / (phi * (n - i + 1)) for i in range(27, 32))
    # Table 6.4 reports AE using the rounded printed predictions, first four only.
    ae = compute_metrics(data.intervals[26:30], [28.44, 34.87, 45.05, 63.63]).ae
    assert ae is not None
    return TextbookResult(values, (28.44, 34.87, 45.05, 63.63, 108.29), ae)
