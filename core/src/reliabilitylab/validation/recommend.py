"""H2: a model recommendation that can be argued line by line.

Four steps, each recorded as evidence:

1. **Trend** — the Laplace verdict from ``classify_trend``, quoted as-is.
2. **Corroboration** — the arithmetic-mean statistic τ(k) and its relative change;
   a descriptive check, not a test.
3. **Data conditions** — observation kind, sample size, censoring; decides which
   models are even applicable.
4. **Fit checks** — classical candidates are fitted on the same data; a primary
   whose fit is not OK is demoted, and AIC orders the likelihood models as
   supporting evidence.

Nothing here reads beyond the data it is given. In the evaluation flow the caller
passes the training segment only (``scope="training_segment"``); in the API the
full data is used with ``scope="full_data"`` and marked exploratory.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from reliabilitylab.data.contracts import EventData, GroupedData
from reliabilitylab.data.eda import summarize
from reliabilitylab.data.trend import TrendKind, TrendVerdict
from reliabilitylab.models.base import FitConfig, FitResult, FitStatus
from reliabilitylab.models.registry import model_registry
from reliabilitylab.solvers import default_fit_config

CRITICAL_MARGIN = 0.1
"""A deciding statistic within 0.1 of the threshold is critical (low confidence)."""

MEAN_CHANGE = 0.1
"""Relative change of τ beyond ±10% counts as rising or falling."""

AIC_COMPARABLE = {
    "event": ("JM", "GO", "MO", "ISS"),
    "grouped": ("GO", "ISS"),
}
"""Models whose AIC share one likelihood and one observation set.

JM, GO, MO and ISS are joint densities of the failure-time sequence on [0, T],
censoring tail included; ARIMA models the (differenced) interval series under a
Gaussian likelihood, so its AIC lives on another scale and is excluded.
"""

BP_MIN_INTERVALS = 50
"""Below this the neural-network model is not recommended; SVR is preferred."""

LAYOUT = {
    TrendKind.GROWTH: (
        ("GO", "MO", "JM"),
        ("ISS", "ARIMA", "GM11", "SVR", "BP"),
        (),
    ),
    TrendKind.S_SHAPED: (
        ("ISS",),
        ("GO", "ARIMA", "GM11", "SVR", "BP"),
        ("JM", "MO"),
    ),
    TrendKind.STABLE: (
        ("ARIMA", "GM11"),
        ("SVR", "BP"),
        ("JM", "GO", "MO", "ISS"),
    ),
    TrendKind.DECAY: (
        ("ARIMA",),
        ("GM11", "SVR", "BP"),
        ("JM", "GO", "MO", "ISS"),
    ),
    TrendKind.INSUFFICIENT: ((), (), ()),
}

GROUPED_ALLOWED = {"GO", "ISS"}

REASON = {
    "GO": "GO 的 m(t)=a(1−e^(−bt)) 描述单调递减的失效强度",
    "MO": "MO 的 m(t)=log(1+λ₀θt)/θ 也是递减强度，形状不同可作对照",
    "JM": "JM 用有限故障数 N₀ 与常数修复率刻画逐个排除故障的过程",
    "ISS": "ISS 的均值函数允许先增后减，对应 S 型失效强度",
    "ARIMA": "时间序列不假设失效机理，在缺少增长证据时作为基准",
    "GM11": "GM11 只需少量样本即可外推，适合样本受限的情形",
    "SVR": "SVR 在样本少时比 BP 稳定，课件 P39 建议小样本优先 SVR",
    "BP": "BP 需要较多样本才能稳定收敛",
}


@dataclass(frozen=True)
class Evidence:
    """One step of the argument."""

    step: str
    title: str
    finding: str
    conclusion: str


@dataclass(frozen=True)
class MeanTest:
    """Arithmetic-mean corroboration."""

    direction: str
    relative_change: float | None
    consistent: bool | None
    note: str


@dataclass(frozen=True)
class RankedModel:
    """A recommended model with its role and reasons."""

    model: str
    role: str
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class RejectedModel:
    """A model that the evidence argues against."""

    model: str
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class AicRow:
    """Fit status and information criterion for one classical model."""

    model: str
    status: str
    aic: float | None
    log_lik: float | None


@dataclass(frozen=True)
class Recommendation:
    """The complete recommendation, shaped like the API schema."""

    dataset: str
    scope: str
    n_used: int
    trend: TrendVerdict
    mean_test: MeanTest
    confidence: str
    recommended: tuple[RankedModel, ...]
    not_recommended: tuple[RejectedModel, ...]
    evidence: tuple[Evidence, ...]
    aic: tuple[AicRow, ...] = ()
    notes: tuple[str, ...] = ()

    def primary(self) -> tuple[str, ...]:
        return tuple(item.model for item in self.recommended if item.role == "primary")

    def secondary(self) -> tuple[str, ...]:
        return tuple(item.model for item in self.recommended if item.role == "secondary")


def training_slice(data: EventData | GroupedData, n_train: int):
    """First ``n_train`` observations with censoring cleared, for the evaluation flow."""
    from dataclasses import replace as _replace

    from reliabilitylab.data.contracts import GroupedData as _Grouped
    from reliabilitylab.data.contracts import from_intervals

    if isinstance(data, EventData):
        if not 1 <= n_train <= data.n:
            raise ValueError("n_train outside the observed failures")
        if n_train == data.n:
            return data
        return from_intervals(
            data.intervals[:n_train],
            unit=data.unit,
            meta=_replace(data.meta, censored=False),
        )
    if not 1 <= n_train <= len(data.counts):
        raise ValueError("n_train outside the observed groups")
    if n_train == len(data.counts):
        return data
    return _Grouped(
        data.edges[: n_train + 1],
        data.counts[:n_train],
        data.unit,
        _replace(data.meta, censored=False),
        data.log,
    )


def _series(data: EventData | GroupedData) -> np.ndarray:
    return data.intervals if isinstance(data, EventData) else data.counts.astype(float)


def _mean_test(data: EventData | GroupedData, category: TrendKind) -> MeanTest:
    """τ(k) = mean of the first k; r = (τ(n) − τ(⌊n/2⌋)) / τ(⌊n/2⌋)."""
    values = _series(data)
    n = len(values)
    half = max(1, n // 2)
    tau_half = float(np.mean(values[:half]))
    tau_full = float(np.mean(values))
    if tau_half == 0:
        return MeanTest(
            "undefined",
            None,
            None,
            f"τ({half})=0，相对变化未定义（τ(n)={tau_full:.4g}）",
        )
    change = (tau_full - tau_half) / tau_half
    direction = (
        "increasing" if change > MEAN_CHANGE else "decreasing" if change < -MEAN_CHANGE else "flat"
    )
    grouped = isinstance(data, GroupedData)
    # Intervals lengthening means growth; group counts falling means growth.
    expected = {
        TrendKind.GROWTH: "decreasing" if grouped else "increasing",
        TrendKind.DECAY: "increasing" if grouped else "decreasing",
        TrendKind.STABLE: "flat",
    }.get(category)
    consistent = None if expected is None else direction == expected
    note = (
        "描述性判断，不是统计检验；"
        + ("分组计数下降表示增长" if grouped else "间隔变长表示增长")
        + ("" if expected else "；S 型不做单向均值判断，仅作记录")
    )
    return MeanTest(direction, change, consistent, note)


def _confidence(
    trend: TrendVerdict,
    mean: MeanTest,
    demoted: int,
    available: bool,
    deciding: float | None,
) -> str:
    if trend.category is TrendKind.INSUFFICIENT or not available:
        return "none"
    critical = (
        deciding is not None
        and math.isfinite(deciding)
        and abs(abs(deciding) - trend.threshold) < CRITICAL_MARGIN
    )
    if critical:
        return "low"
    if mean.consistent is False or demoted:
        return "medium"
    return "high"


def _fit(model_name: str, data, config: FitConfig) -> FitResult:
    registry = model_registry()
    key = model_name.lower()
    if key not in registry:
        return FitResult(
            model_name, {}, None, math.nan, math.nan, 0, FitStatus.FAILED, ("未安装",), "", 0.0
        )
    try:
        return registry[key]().fit(data, config)
    except Exception as exc:  # noqa: BLE001 - report the reason instead of crashing
        return FitResult(
            model_name,
            {},
            None,
            math.nan,
            math.nan,
            0,
            FitStatus.FAILED,
            (f"{type(exc).__name__}: {exc}",),
            "",
            0.0,
        )


def _aic_finding(rows: list[AicRow], arima: FitResult | None) -> str:
    """Step-4 text: comparable AIC ranking, then ARIMA stated separately."""
    text = (
        "；".join(
            f"{row.model} {row.status}" + (f"（AIC {row.aic:.1f}）" if row.aic is not None else "")
            for row in rows
        )
        or "没有可比较的似然模型"
    )
    if arima is not None:
        text += f"；ARIMA 拟合状态 {arima.status.value}（似然对象为间隔序列，不参与 AIC 比较）"
    return text


def recommend(
    data: EventData | GroupedData,
    *,
    config: FitConfig | None = None,
    scope: str = "full_data",
) -> Recommendation:
    """Build the four-step recommendation for ``data``."""
    if scope not in ("full_data", "training_segment"):
        raise ValueError("scope must be full_data or training_segment")
    config = config or default_fit_config()
    grouped = isinstance(data, GroupedData)
    n_used = int(len(data.counts)) if grouped else data.n
    report = summarize(data)
    trend = report.verdict
    category = trend.category

    mean = _mean_test(data, category)
    primary, secondary, rejected = LAYOUT[category]
    allowed = GROUPED_ALLOWED if grouped else None
    grouped_rejects = tuple(
        model for model in (*primary, *secondary) if allowed and model not in allowed
    )
    primary = tuple(model for model in primary if not allowed or model in allowed)
    secondary = tuple(model for model in secondary if not allowed or model in allowed)

    # A model must not appear in both columns. The sample-size rule is therefore
    # applied to the candidate pool *before* ranking, not afterwards: dropping BP
    # from `secondary` after it had already been ranked left it in both lists.
    early_rejects: list[RejectedModel] = []
    if not grouped and n_used < BP_MIN_INTERVALS and "BP" in secondary:
        secondary = tuple(model for model in secondary if model != "BP")
        early_rejects.append(
            RejectedModel(
                "BP",
                (
                    f"间隔数 {n_used} < {BP_MIN_INTERVALS}：样本少时 BP 难以稳定收敛，"
                    "课件 P39 建议优先 SVR",
                ),
            )
        )

    laplace = np.asarray(report.laplace, dtype=float)
    # The peak-segment statistic only exists for S-shaped data. Growth, stable and
    # decaying series are decided by the final Laplace value; using a segment
    # statistic there would compare a number that the verdict never used.
    if category is TrendKind.S_SHAPED and trend.segment_u is not None:
        decisive = trend.segment_u
    else:
        decisive = float(laplace[-1]) if laplace.size and np.isfinite(laplace[-1]) else None

    notes: list[str] = []
    if grouped:
        notes.append("分组数据只能用 GO、ISS 的分组似然")
    elif n_used < BP_MIN_INTERVALS:
        notes.append(f"间隔数 {n_used} < {BP_MIN_INTERVALS}，BP 不推荐（样本少时优先 SVR）")
    if isinstance(data, EventData) and data.meta.censored:
        notes.append("数据右侧删失；推荐只依据已观测的失效时刻")
    if "ARIMA" in (*primary, *secondary):
        notes.append(
            "ARIMA 的似然建立在（差分后的）间隔序列上，与 JM、GO、MO、ISS 不可比，未参与 AIC 排序"
        )

    comparable = AIC_COMPARABLE["grouped" if grouped else "event"]
    aic_rows: list[AicRow] = []
    statuses: dict[str, FitResult] = {}
    for model_name in (*primary, *secondary):
        if model_name in ("GM11", "SVR", "BP"):
            continue
        if grouped and model_name not in GROUPED_ALLOWED:
            continue
        fit = _fit(model_name, data, config)
        statuses[model_name] = fit
        if model_name not in comparable:
            # ARIMA is still fitted: its status decides demotion. Its AIC is not
            # comparable to the event-time likelihoods and must not be ranked here.
            continue
        aic_rows.append(
            AicRow(
                model_name,
                fit.status.value,
                float(fit.aic) if np.isfinite(fit.aic) else None,
                float(fit.log_lik) if np.isfinite(fit.log_lik) else None,
            )
        )
    aic_rows.sort(key=lambda row: (row.aic is None, row.aic if row.aic is not None else math.inf))

    def ok(name: str) -> bool:
        fit = statuses.get(name)
        return fit is not None and fit.status is FitStatus.OK

    demoted = 0
    ranked: list[RankedModel] = []
    for model_name in primary:
        reasons = [REASON[model_name]]
        fit = statuses.get(model_name)
        if fit is not None and fit.status is not FitStatus.OK:
            demoted += 1
            reasons.append(f"拟合状态 {fit.status.value}：" + "；".join(fit.warnings[:2]))
            if model_name in ("ISS",) and "退化为 GO" in " ".join(fit.warnings):
                reasons.append("β→0，退化为 GO")
            continue
        ranked.append(RankedModel(model_name, "primary", tuple(reasons)))
    for model_name in secondary:
        if grouped and model_name not in GROUPED_ALLOWED:
            continue
        reasons = [REASON[model_name]]
        fit = statuses.get(model_name)
        if fit is not None:
            reasons.append("拟合状态 " + fit.status.value)
        ranked.append(RankedModel(model_name, "secondary", tuple(reasons)))
    # A demoted primary stays visible as a secondary with the failure spelled out.
    for model_name in primary:
        fit = statuses.get(model_name)
        if fit is not None and fit.status is not FitStatus.OK:
            ranked.append(
                RankedModel(
                    model_name,
                    "secondary",
                    (REASON[model_name], f"首选降级：拟合状态 {fit.status.value}"),
                )
            )

    rejected_models = []
    for model_name in rejected:
        if grouped and model_name not in GROUPED_ALLOWED:
            # 分组数据缺少失效间隔，这个限制比趋势形状更根本，先说它。
            rejected_models.append(
                RejectedModel(model_name, ("分组数据不能构造失效间隔，该模型不可用",))
            )
            continue
        rejected_models.append(
            RejectedModel(
                model_name,
                (
                    "S 型失效强度先增后减，与单调递减的假设不符"
                    if category is TrendKind.S_SHAPED
                    else "没有增长证据，增长模型的假设不成立"
                    if category is TrendKind.STABLE
                    else "可靠性在退化，增长模型不适用",
                ),
            )
        )
    rejected_models.extend(early_rejects)
    if grouped:
        rejected_models.extend(
            RejectedModel(model_name, ("分组数据不能构造失效间隔，该模型不可用",))
            for model_name in dict.fromkeys(grouped_rejects)
            if model_name not in rejected
        )

    confidence = _confidence(trend, mean, demoted, bool(ranked), decisive)

    deciding = trend.segment_u
    trend_finding = "；".join(trend.reasons) or "无判定理由"
    if deciding is not None:
        trend_finding += f"；峰后检验值 {deciding:.4f}，阈值 ±{trend.threshold:.4f}"
    evidence = (
        Evidence(
            "1 趋势",
            "Laplace 趋势判定",
            trend_finding,
            trend.category.value,
        ),
        Evidence(
            "2 印证",
            "算术平均 τ(k) 的印证",
            f"方向 {mean.direction}，相对变化 "
            + ("未定义" if mean.relative_change is None else f"{mean.relative_change:+.1%}"),
            "一致" if mean.consistent else "不一致" if mean.consistent is False else "不适用",
        ),
        Evidence(
            "3 数据条件",
            "观测形态与样本量",
            ("分组计数" if grouped else "失效间隔")
            + f"，{n_used} 个观测"
            + ("；有右侧删失" if not grouped and data.meta.censored else ""),
            "候选池 " + ("GO、ISS" if grouped else "见映射表"),
        ),
        Evidence(
            "4 拟合检查",
            "候选模型的拟合状态与 AIC",
            _aic_finding(aic_rows, statuses.get("ARIMA")),
            "首选可用" if not demoted else f"{demoted} 个首选降级",
        ),
    )

    return Recommendation(
        dataset=data.meta.name,
        scope=scope,
        n_used=n_used,
        trend=trend,
        mean_test=mean,
        confidence=confidence,
        recommended=tuple(ranked),
        not_recommended=tuple(rejected_models),
        evidence=evidence,
        aic=tuple(aic_rows),
        notes=tuple(notes),
    )
