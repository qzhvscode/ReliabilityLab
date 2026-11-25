"""Data health check: what a data set can and cannot support, without changing it.

Every item is a :class:`Finding` computed from the observations alone; no model is
fitted, nothing is removed, sorted, smoothed or rounded.
"""

from __future__ import annotations

import math

import numpy as np

from reliabilitylab.data.contracts import EventData, GroupedData
from reliabilitylab.data.io import flag_outliers
from reliabilitylab.decision.insights import INFO, NOTICE, SMALL_SAMPLE, WARNING, Finding

MIN_ROLLING = 20
"""The rolling protocol needs at least this many failures before its first forecast."""
EXPONENTIAL_OUTLIER_SHARE = 0.25 * 3**-1.5
"""P(X > Q3 + 1.5 IQR) for any exponential distribution, about 4.8%."""
TIE_SHARE = 0.5
LONG_SHARE = 0.25


def _finding(code: str, level: str, statement: str, method: str, principle: str, **evidence):
    return Finding(
        code,
        "data",
        level,
        statement,
        method,
        principle,
        evidence={key: float(value) for key, value in evidence.items()},
    )


def _places(indices: np.ndarray) -> str:
    shown = "、".join(str(int(i) + 1) for i in indices[:8])
    return f"第 {shown} 次" + ("等" if len(indices) > 8 else "")


def _size(n: int) -> Finding:
    if n <= MIN_ROLLING:
        level, text = WARNING, f"只有 {n} 次失效，不足以做默认的滚动评测。"
    elif n < SMALL_SAMPLE:
        level, text = NOTICE, f"只有 {n} 次失效，属于小样本，参数区间会比较宽。"
    else:
        level, text = INFO, f"共 {n} 次失效，样本量够做滚动评测。"
    return _finding(
        "sample_size",
        level,
        text,
        f"n = {n}；默认滚动起点为 max(⌈n/2⌉, {MIN_ROLLING})，起点必须小于 n；"
        f"n < {SMALL_SAMPLE} 视为小样本。",
        "样本越小，极大似然估计的渐近性质越不可靠，模型之间的差距也越难分清。",
        n=n,
    )


def _zeros(x: np.ndarray) -> Finding:
    zeros = np.flatnonzero(x == 0)
    if not len(zeros):
        return _finding(
            "zero_intervals", INFO, "没有零间隔。", "逐个检查间隔是否等于 0。", "", count=0
        )
    return _finding(
        "zero_intervals",
        NOTICE,
        f"有 {len(zeros)} 个零间隔（{_places(zeros)}失效）。",
        f"间隔恰为 0 的共 {len(zeros)} 个，占 {len(zeros) / len(x):.1%}；原样保留。",
        "连续时间模型中两次失效同时发生的概率为 0，零间隔通常来自记录精度；"
        "实际值为 0 的点上相对误差 AE 无定义，评分时会单独计数。",
        count=len(zeros),
    )


def _ties(x: np.ndarray) -> Finding:
    unique = len(np.unique(x))
    share = 1 - unique / len(x)
    high = share >= TIE_SHARE
    return _finding(
        "ties",
        NOTICE if high else INFO,
        f"{share:.0%} 的间隔是重复取值，记录可能比较粗。" if high else "间隔取值没有大量重复。",
        f"{len(x)} 个间隔中有 {unique} 个不同取值，重复比例 {share:.1%}（阈值 {TIE_SHARE:.0%}）。",
        "连续分布几乎不会产生相同取值；重复多说明时间被取整，"
        "u 图等以连续分布为前提的检验会受影响。",
        share=share,
    )


def _granularity(x: np.ndarray, unit: str) -> Finding:
    positive = x[x > 0]
    integers = bool(len(positive)) and bool(np.all(positive == np.floor(positive)))
    step = math.gcd(*(int(v) for v in positive)) if integers else 0
    minute = float(np.mean(np.remainder(x, 60) == 0))
    if step > 1:
        return _finding(
            "granularity",
            NOTICE,
            f"所有间隔都是 {step} 的整数倍，记录粒度是 {step}（{unit}）。",
            f"非零间隔的最大公约数为 {step}。",
            "比记录粒度更细的差异没有信息；预测值的小数位不代表精度。",
            step=step,
        )
    if "second" in unit.lower() and minute >= TIE_SHARE:
        return _finding(
            "granularity",
            NOTICE,
            f"{minute:.0%} 的间隔恰为整分钟，很可能是按分钟记录后换算成秒。",
            f"能被 60 整除的间隔占 {minute:.1%}（阈值 {TIE_SHARE:.0%}）。",
            "按分钟取整会带来最多约半分钟的误差，短间隔受影响最大。",
            divisible_by_60=minute,
        )
    return _finding(
        "granularity",
        INFO,
        "没有发现成倍取整的痕迹。",
        "检查最大公约数"
        + ("以及整分钟比例" if "second" in unit.lower() else "")
        + "；小于阈值的取整不会报告。",
        "",
    )


def _outliers(x: np.ndarray) -> Finding:
    flagged = np.flatnonzero(flag_outliers(x))
    share = len(flagged) / len(x)
    many = share >= 3 * EXPONENTIAL_OUTLIER_SHARE
    where = f"（{_places(flagged)}失效）" if len(flagged) else ""
    return _finding(
        "outliers",
        NOTICE if many else INFO,
        f"按四分位距规则有 {len(flagged)} 个间隔偏大或偏小{where}，没有删除。",
        f"1.5 倍四分位距规则标出 {share:.1%}；"
        f"间隔若服从同一指数分布，也会有约 {EXPONENTIAL_OUTLIER_SHARE:.1%} 被标出。",
        "可靠性增长会让后期间隔自然变长，因此被标出不等于记录错误；"
        "是否为误记只能对照原始来源判断。",
        share=share,
    )


def _longest(x: np.ndarray) -> Finding:
    total = float(np.sum(x))
    top = int(np.argmax(x))
    share = float(x[top]) / total if total > 0 else 0.0
    high = share >= LONG_SHARE
    return _finding(
        "longest_interval",
        NOTICE if high else INFO,
        f"最长的一个间隔（第 {top + 1} 次失效）占总时长的 {share:.0%}"
        + ("，单个观测对估计影响很大。" if high else "。"),
        f"最长间隔 / 总时长 = {share:.1%}（阈值 {LONG_SHARE:.0%}）。",
        "NHPP 的似然通过失效时刻和总时长起作用，单个超长间隔可能主导参数。",
        share=share,
    )


def health_findings(data: EventData | GroupedData) -> tuple[Finding, ...]:
    """Every check for one data set, including the ones it passes."""
    if isinstance(data, GroupedData):
        return _grouped(data)
    if not isinstance(data, EventData):
        raise TypeError("Expected EventData or GroupedData")
    x = np.asarray(data.intervals, dtype=float)
    out = [
        _size(data.n),
        _zeros(x),
        _ties(x),
        _granularity(x, data.unit),
        _outliers(x),
        _longest(x),
    ]
    tail = float(data.end_time) - float(data.times[-1])
    if tail > 0:
        out.append(
            _finding(
                "censored_tail",
                INFO,
                f"最后一次失效之后又观测了 {tail:.4g}（{data.unit}）没有失效。",
                f"观测截止 {float(data.end_time):.6g}，最后一次失效 {float(data.times[-1]):.6g}。",
                "这段时间是右删失信息，说明可靠性不低于最后一个间隔所示的水平。",
                tail=tail,
            )
        )
    return tuple(out)


def _grouped(data: GroupedData) -> tuple[Finding, ...]:
    counts = np.asarray(data.counts)
    bins = len(counts)
    empty = np.flatnonzero(counts == 0)
    total = int(counts.sum())
    widths = np.diff(np.asarray(data.edges, dtype=float))
    equal = bool(np.allclose(widths, widths[0]))
    return (
        _finding(
            "grouped",
            NOTICE,
            "这是分组计数数据，不能做留出与滚动实验。",
            f"{bins} 个区间，共 {total} 次失效；实验与结论卡需要每次失效的时刻。",
            "区间内的失效时刻未知，系统不会把它们均匀摊开当作真实时刻。",
            bins=bins,
            total=total,
        ),
        _finding(
            "empty_bins",
            NOTICE if len(empty) / bins >= TIE_SHARE else INFO,
            f"{len(empty)} / {bins} 个区间没有失效。",
            f"空区间占 {len(empty) / bins:.1%}（阈值 {TIE_SHARE:.0%}）。",
            "空区间是有效观测，参与似然；比例过高时分组可能过细。",
            count=len(empty),
        ),
        _finding(
            "bin_width",
            INFO if equal else NOTICE,
            "各区间等宽。" if equal else "各区间宽度不同，直接比较计数会误导。",
            f"最小宽度 {widths.min():.4g}，最大宽度 {widths.max():.4g}。",
            "不等宽时应比较单位时间的失效数。",
        ),
    )
