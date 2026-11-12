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


@dataclass(frozen=True)
class GMTextbookResult:
    """Rolling textbook window fits and both mixed and consistent interval conventions."""

    m: int
    alphas: tuple[float, ...]
    mean_alpha: float
    grade: int
    times: tuple[float, ...]
    textbook_intervals: tuple[float, ...]
    actual_based_intervals: tuple[float, ...]
    convention: str = "textbook_mixed"
    note: str = "第27项减实测时刻；第28–31项减上次预测时刻，仅供教材核对"


def replicate_table_6_3_6_4_gm(m: int) -> GMTextbookResult:
    """Reproduce GM tables using five observed rolling windows (textbook E6)."""
    import numpy as np

    from reliabilitylab.models.gm11 import fit_window, grade

    if not isinstance(m, int) or isinstance(m, bool) or m < 4 or m > 26:
        raise ValueError("m must be an integer between 4 and 26")
    data = load_dataset("ntds")
    if not isinstance(data, EventData):
        raise ValueError("NTDS must contain events")
    fits = [fit_window(data.times[i - m : i]) for i in range(26, 31)]
    predicted = np.array([f.next_time for f in fits])
    alphas = tuple(f.alpha for f in fits)
    mean_alpha = float(np.mean(alphas))
    mixed = np.diff(np.r_[data.times[25], predicted])
    consistent = predicted - data.times[25:30]
    return GMTextbookResult(
        m, alphas, mean_alpha, grade(mean_alpha), tuple(predicted), tuple(mixed), tuple(consistent)
    )
