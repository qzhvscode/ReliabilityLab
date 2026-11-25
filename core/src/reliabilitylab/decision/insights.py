"""Rule-based findings: each sentence is produced from computed evidence, never free text.

A finding carries three wordings of the *same* result (B4): ``statement`` for the
reader, ``method`` with the statistics behind it, ``principle`` explaining the idea.
``level`` marks what deserves attention (B5): ``info``, ``notice`` or ``warning``.

Rules only read results that were already computed; nothing is fitted here and no
test is re-run. A missing statistic yields no finding instead of a default claim.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from reliabilitylab.data.eda import EdaReport
from reliabilitylab.data.trend import TrendKind
from reliabilitylab.decision.conclusion import BOOTSTRAP_WARN_SHARE, ConclusionCard
from reliabilitylab.validation.recommend import CRITICAL_MARGIN, Recommendation

ALPHA = 0.05
RUNS_Z = 1.96
MIN_POINTS = 10
SMALL_SAMPLE = 30
LOW_R2 = 0.1
TIE = 1e-3
"""Scores within 0.1% of the best are reported as tied, not ranked."""
INFO, NOTICE, WARNING = "info", "notice", "warning"


@dataclass(frozen=True)
class Finding:
    """One sentence about the results, with the evidence it rests on."""

    code: str
    topic: str
    level: str
    statement: str
    method: str
    principle: str
    model: str | None = None
    evidence: Mapping[str, float] = field(default_factory=dict)


def _num(value: float) -> str:
    return f"{value:.4g}"


def _usable(value: float | None) -> bool:
    return value is not None and math.isfinite(value)


TREND_TEXT = {
    TrendKind.GROWTH: "可靠性在增长：失效间隔总体在变长。",
    TrendKind.S_SHAPED: "失效强度先升后降（S 型）：前期失效变密，之后可靠性才增长。",
    TrendKind.STABLE: "没有检出显著的增长或退化趋势。",
    TrendKind.DECAY: "可靠性在退化：失效间隔总体在变短。",
    TrendKind.INSUFFICIENT: "证据不足，不能判断趋势。",
}
STATUS_TEXT = {
    "at_boundary": "的参数估计落在可行域边界",
    "not_identifiable": "的参数不可辨识，没有有限的最优解",
    "not_converged": "的求解没有收敛",
    "failed": "拟合失败",
}
STATUS_PRINCIPLE = {
    "at_boundary": "边界估计说明数据不支持该参数取内部值；常规标准误不适用。",
    "not_identifiable": "似然沿某个方向一直上升或保持平坦，数据不足以确定参数。",
    "not_converged": "优化器没有到达驻点，参数不可用。",
    "failed": "输入不满足模型要求或计算出错，原因见模型状态。",
}


def dataset_findings(report: EdaReport, advice: Recommendation) -> tuple[Finding, ...]:
    """Trend, data conditions, recommendation and fit anomalies for one dataset."""
    verdict = advice.trend
    steps = {item.step[:1]: item for item in advice.evidence}
    out = [
        Finding(
            "trend",
            "trend",
            WARNING if verdict.category is TrendKind.DECAY else INFO,
            TREND_TEXT[verdict.category],
            "Laplace 检验：" + ("；".join(verdict.reasons) or "无判定理由"),
            "Laplace 因子 u 比较失效时刻的重心与观测区间中点："
            "u 显著为负表示失效集中在前期，即可靠性增长。",
            evidence={"threshold": verdict.threshold},
        )
    ]
    if advice.confidence == "low":
        out.append(
            Finding(
                "trend_critical",
                "trend",
                WARNING,
                "趋势判定处于临界状态，结论容易随数据变化而改变。",
                f"判定统计量与阈值 ±{_num(verdict.threshold)} 相差不到 {CRITICAL_MARGIN}："
                + "；".join(verdict.reasons),
                "检验统计量紧贴阈值时，少量观测的变化就可能翻转判定。",
            )
        )
    if advice.mean_test.consistent is False:
        out.append(
            Finding(
                "mean_inconsistent",
                "trend",
                NOTICE,
                "算术平均的走势与 Laplace 判定不一致。",
                steps["2"].finding,
                "算术平均 τ(k) 只作描述性印证；两者不一致时应降低对趋势结论的信心。",
            )
        )
    if report.n < SMALL_SAMPLE:
        out.append(
            Finding(
                "small_sample",
                "data",
                NOTICE,
                f"样本较小（{report.n} 个观测），参数区间会较宽。",
                f"n = {report.n}，提示线为 {SMALL_SAMPLE}（经验值，不是检验）。",
                "极大似然的正态近似依赖样本量，小样本下宜同时看剖面区间和 bootstrap。",
                evidence={"n": float(report.n)},
            )
        )
    if report.zero_indices and report.kind != "grouped_counts":
        out.append(
            Finding(
                "zero_intervals",
                "data",
                NOTICE,
                f"数据中有 {len(report.zero_indices)} 个零间隔，相对误差在这些点没有定义。",
                "位置（从 1 起）：" + "、".join(str(item) for item in report.zero_indices),
                "零间隔按原值保留；AE、MSPE 的分母为零，这些点单独计数。",
                evidence={"count": float(len(report.zero_indices))},
            )
        )
    if _usable(report.divisible_by_60) and report.divisible_by_60 > 0.8:
        out.append(
            Finding(
                "coarse_clock",
                "data",
                NOTICE,
                "多数观测能被 60 整除，数据可能按分钟记录。",
                f"可被 60 整除的比例为 {report.divisible_by_60:.1%}。",
                "记录精度会影响零间隔和小间隔的含义；这里只提示，不修改数据。",
                evidence={"share": float(report.divisible_by_60)},
            )
        )
    primary, secondary = advice.primary(), advice.secondary()
    if primary:
        out.append(
            Finding(
                "recommendation",
                "selection",
                INFO,
                f"按趋势与拟合检查，首选 {'、'.join(primary)}。",
                f"趋势 {verdict.category.value}；拟合检查：{steps['4'].finding}",
                "推荐依据数据形态、模型假设和拟合状态；全部数据上的推荐只作探索，评测流程只用训练段。",
            )
        )
    else:
        out.append(
            Finding(
                "recommendation_none",
                "selection",
                WARNING,
                "没有可以作为首选的模型。",
                f"趋势 {verdict.category.value}；备选：{'、'.join(secondary) or '无'}。",
                "证据不足，或首选模型的拟合状态都不正常时，不给首选。",
            )
        )
    for row in advice.aic:
        if row.status in STATUS_TEXT:
            out.append(
                Finding(
                    f"fit_{row.status}",
                    "selection",
                    NOTICE,
                    f"{row.model} {STATUS_TEXT[row.status]}。",
                    f"拟合状态 {row.status}"
                    + (f"，AIC {_num(row.aic)}" if _usable(row.aic) else ""),
                    STATUS_PRINCIPLE[row.status],
                    model=row.model,
                )
            )
    return tuple(out)


DENSITY_NOTE = {
    "ARIMA": "ARIMA 的预测分布是正态近似，间隔非负且右偏时会失真。",
    "GO": "GO 的预测分布是亏损分布（有概率不再失效），按原值使用。",
    "ISS": "ISS 的预测分布是亏损分布（有概率不再失效），按原值使用。",
}


@dataclass(frozen=True)
class ModelScore:
    """Metrics of one model on the shared scoring points."""

    model: str
    n_used: int
    mae: float | None
    rmse: float | None
    ae: float | None
    r2: float | None


def accuracy_findings(
    scores: Sequence[ModelScore], n_points: int, *, scope: str
) -> tuple[Finding, ...]:
    """Ranking on shared points; also says when metrics disagree or explain little."""
    best: dict[str, tuple[float, tuple[str, ...]]] = {}
    for name in ("mae", "rmse", "ae"):
        values = {row.model: getattr(row, name) for row in scores}
        usable = {model: value for model, value in values.items() if _usable(value)}
        if len(usable) >= 2:
            low = min(usable.values())
            tied = sorted(m for m, value in usable.items() if value <= low * (1 + TIE))
            best[name] = (low, tuple(tied))
    if "mae" not in best:
        return ()
    low, top = best["mae"]
    names = "、".join(top)
    out = [
        Finding(
            "best_mae",
            "accuracy",
            INFO,
            f"在 {n_points} 个共同评分点上，{names} 的平均绝对误差最小"
            + ("（并列）。" if len(top) > 1 else "。"),
            f"{scope}，MAE = {_num(low)}，参与比较的模型 {len(scores)} 个；"
            f"相差不超过 {TIE:.1%} 视为并列。",
            "只有在同一批点上比较才公平；名次是描述性的，没有做显著性检验。",
            model=top[0] if len(top) == 1 else None,
            evidence={"mae": float(low), "points": float(n_points)},
        )
    ]
    if n_points < MIN_POINTS:
        out.append(
            Finding(
                "few_points",
                "accuracy",
                WARNING,
                f"共同评分点只有 {n_points} 个，排名不可靠。",
                f"{scope}的共同点少于 {MIN_POINTS} 个。",
                "点太少时，一两个极端间隔就会改变名次。",
                evidence={"points": float(n_points)},
            )
        )
    shared = set.intersection(*(set(models) for _, models in best.values()))
    if not shared:
        out.append(
            Finding(
                "metrics_disagree",
                "accuracy",
                NOTICE,
                "不同指标选出的最优模型不一致。",
                "；".join(
                    f"{name.upper()} 最小：{'、'.join(models)}（{_num(value)}）"
                    for name, (value, models) in best.items()
                ),
                "RMSE 受少数大误差主导，AE 会放大小间隔上的误差，MAE 介于两者之间。",
            )
        )
    r2 = [row for row in scores if _usable(row.r2)]
    if r2:
        high = max(r2, key=lambda row: (row.r2, row.model))
        if high.r2 < LOW_R2:
            out.append(
                Finding(
                    "low_r2",
                    "accuracy",
                    NOTICE,
                    "所有模型都只能解释失效间隔的很小一部分波动。",
                    f"R² 最高为 {_num(high.r2)}（{high.model}），提示线 {LOW_R2}（经验值）。",
                    "R² 接近 0 表示点预测与直接用均值相差不大；模型的价值更多在趋势判断。",
                    model=high.model,
                    evidence={"r2": float(high.r2)},
                )
            )
    return tuple(out)


def coverage_finding(model: str, status: str, n_used: int, n_total: int) -> Finding | None:
    """A model that gave no prediction on some points, or whose fit is not OK."""
    if n_total <= 0 or n_used >= n_total:
        return None
    share = n_used / n_total
    return Finding(
        "missing_predictions",
        "accuracy",
        WARNING if share < 0.5 else NOTICE,
        f"{model} 在 {n_total} 个评测点中有 {n_total - n_used} 个没有给出预测。",
        f"有效 {n_used}/{n_total}（{share:.0%}），拟合状态 {status}。",
        "没有预测是模型明确给出的结果（例如没有有限中位数、错误已耗尽、不可辨识），不用其他值代替。",
        model=model,
        evidence={"used": float(n_used), "total": float(n_total)},
    )


def residual_findings(
    model: str, n: int, ljung_box_p: float | None, lag: int | None, runs_z: float | None
) -> tuple[Finding, ...]:
    """Independence of the residuals; silent when no test was run."""
    tests = []
    reject = False
    if _usable(ljung_box_p):
        tests.append(f"Ljung–Box（滞后 {lag}）p = {_num(ljung_box_p)}")
        reject |= ljung_box_p < ALPHA
    if _usable(runs_z):
        tests.append(f"游程检验 Z = {_num(runs_z)}")
        reject |= abs(runs_z) > RUNS_Z
    if not tests:
        return ()
    return (
        Finding(
            "residual_dependent" if reject else "residual_not_rejected",
            "residual",
            NOTICE if reject else INFO,
            f"{model} 的残差检验拒绝独立性，还有没被模型解释的规律。"
            if reject
            else f"{model} 的残差检验没有发现自相关的证据。",
            f"n = {n}；" + "；".join(tests) + f"；显著性水平 {ALPHA}。",
            "没有拒绝不等于证明独立；两个检验中有一个拒绝就提示。",
            model=model,
            evidence={
                key: float(value)
                for key, value in (("ljung_box_p", ljung_box_p), ("runs_z", runs_z))
                if _usable(value)
            },
        ),
    )


def calibration_findings(
    model: str,
    n: int,
    u: tuple[float, float, str] | None,
    y: tuple[float, float] | None,
) -> tuple[Finding, ...]:
    """u-plot ``(D, p, direction)`` and y-plot ``(D, p)`` readings for one model.

    The direction is only claimed when the u-plot deviation is significant; a
    direction always exists numerically, even for a perfectly calibrated model.
    """
    out = []
    if u is not None and _usable(u[1]):
        d, p, direction = u
        significant = p < ALPHA
        meaning = {
            "偏乐观": "实际失效间隔普遍短于预测，发布决策宜保守",
            "偏悲观": "实际失效间隔普遍长于预测",
        }.get(direction, "")
        out.append(
            Finding(
                "u_biased" if significant else "u_not_rejected",
                "calibration",
                WARNING
                if significant and direction == "偏乐观"
                else NOTICE
                if significant
                else INFO,
                f"{model} 的预测分布{direction}：{meaning}。"
                if significant and meaning
                else f"{model} 的预测分布没有检出显著的整体偏差。",
                f"u-plot：n = {n}，KS D = {_num(d)}，p = {_num(p)}，最大偏差方向 {direction}。",
                "u 是预测分布在实测处的累积概率，预测可信时应近似均匀。"
                "相邻步共享历史，p 值只作参考。" + DENSITY_NOTE.get(model, ""),
                model=model,
                evidence={"d": float(d), "p": float(p)},
            )
        )
    if y is not None and _usable(y[1]) and y[1] < ALPHA:
        out.append(
            Finding(
                "y_drift",
                "calibration",
                NOTICE,
                f"{model} 的预测偏差随时间变化。",
                f"y-plot：KS D = {_num(y[0])}，p = {_num(y[1])}。",
                "y-plot 偏离对角线表示偏差不是恒定的，整体校正也不能消除。",
                model=model,
                evidence={"d": float(y[0]), "p": float(y[1])},
            )
        )
    return tuple(out)


def likelihood_finding(log_likelihood: Mapping[str, float], steps: int) -> Finding | None:
    """Which predictive distribution fits best on the common steps (sequential PLR)."""
    usable = {name: value for name, value in log_likelihood.items() if _usable(value)}
    if len(usable) < 2 or steps < 3:
        return None
    order = sorted(usable, key=lambda name: (-usable[name], name))
    first, second = order[0], order[1]
    gap = usable[first] - usable[second]
    return Finding(
        "best_density",
        "calibration",
        INFO,
        f"{first} 的预测分布整体最贴近实测。",
        f"{steps} 个共同步上的预测对数似然和 {_num(usable[first])}，"
        f"比第二名 {second} 高 {_num(gap)}（即 ln PLR）。",
        "序贯似然比较的是整个预测分布，与只看点预测的 MAE 名次不必一致；没有做显著性检验。",
        model=first,
        evidence={"ln_plr": float(gap), "steps": float(steps)},
    )


def _interval(item: tuple[float | None, float | None] | None) -> str:
    if item is None:
        return "无"
    low, high = ("无" if value is None else _num(value) for value in item)
    return f"[{low}, {high}]"


def release_findings(card: ConclusionCard) -> tuple[Finding, ...]:
    """Release question answered from the conclusion card."""
    by_key = {item.key: item for item in card.quantities}
    principle = "结论以所选模型成立为前提；区间只反映参数估计的不确定性。"
    out = []
    remaining = by_key.get("remaining_failures")
    if remaining is not None:
        out.append(
            Finding(
                "remaining",
                "release",
                INFO,
                f"{card.model} 估计还剩约 {_num(remaining.value)} 个错误。"
                if remaining.value is not None
                else f"{card.model} 不能给出剩余错误数。",
                f"delta 区间 {_interval(remaining.delta)}，"
                f"bootstrap 区间 {_interval(remaining.bootstrap)}"
                + (f"；{remaining.note}" if remaining.note else ""),
                principle,
                model=card.model,
            )
        )
    wait = by_key.get("time_to_target_reliability")
    if wait is not None and card.target_reliability is not None:
        target = f"任务时长 {_num(card.mission)}、目标可靠度 {_num(card.target_reliability)}"
        if wait.value is None:
            level, text = WARNING, f"按 {card.model}，{target} 达不到。"
        elif wait.value <= 0:
            level, text = INFO, f"按 {card.model}，{target} 当前已达标。"
        else:
            level = NOTICE
            text = f"按 {card.model}，{target} 还需测试约 {_num(wait.value)} {wait.unit}。"
        out.append(
            Finding(
                "target",
                "release",
                level,
                text,
                f"delta 区间 {_interval(wait.delta)}，bootstrap 区间 {_interval(wait.bootstrap)}"
                + (f"；{wait.note}" if wait.note else ""),
                principle,
                model=card.model,
            )
        )
        if (
            wait.value is not None
            and wait.value <= 0
            and wait.bootstrap is not None
            and (wait.bootstrap[1] is None or wait.bootstrap[1] > 0)
        ):
            out.append(
                Finding(
                    "target_uncertain",
                    "release",
                    WARNING,
                    "点估计已达标，但 bootstrap 区间的上端不为 0，不能排除还没有达标。",
                    f"bootstrap 区间 {_interval(wait.bootstrap)}。",
                    "点估计恰好越过门槛时，要看区间是否整体越过。",
                    model=card.model,
                )
            )
    share = card.bootstrap_failed / card.bootstrap_b if card.bootstrap_b else 0.0
    if share > BOOTSTRAP_WARN_SHARE:
        out.append(
            Finding(
                "bootstrap_unreliable",
                "release",
                WARNING,
                "bootstrap 中拟合失败的比例过高，区间不可靠。",
                f"{card.bootstrap_failed}/{card.bootstrap_b} 组失败（{share:.0%}），"
                f"提示线 {BOOTSTRAP_WARN_SHARE:.0%}。",
                "失败的组不是随机缺失，只用成功的组会使区间有偏。",
                model=card.model,
                evidence={"share": share},
            )
        )
    return tuple(out)
