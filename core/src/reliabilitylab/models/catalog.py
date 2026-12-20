"""Offline formulas from published NHPP model families."""

from dataclasses import dataclass

from reliabilitylab.models.formula import Formula

FEATURES = ("imperfect_debugging", "testing_effort", "fault_introduction", "s_shaped", "power_law")


@dataclass(frozen=True)
class Source:
    title: str
    authors: tuple[str, ...]
    year: int
    venue: str
    doi: str | None
    location: str
    status: str = "verified"


@dataclass(frozen=True)
class Parameter:
    name: str
    meaning: str
    constraints: str = "> 0"


@dataclass(frozen=True)
class CatalogEntry:
    key: str
    name: str
    expression: str
    parameters: tuple[Parameter, ...]
    data_kinds: tuple[str, ...]
    trends: tuple[str, ...]
    tags: tuple[str, ...]
    assumptions: tuple[str, ...]
    references: tuple[Source, ...]


OKAMURA = Source(
    "Application of EM Algorithm to NHPP-Based Software Reliability Assessment with "
    "Generalized Failure Count Data",
    ("Hiroyuki Okamura", "Tadashi Dohi"),
    2021,
    "Mathematics",
    "10.3390/math9090985",
    "Section 2.1, equation (2) and Table 1",
)
DELAYED = Source(
    "S-Shaped Reliability Growth Modeling for Software Error Detection",
    ("Shigeru Yamada", "Mitsuru Ohba", "Shunji Osaki"),
    1983,
    "IEEE Transactions on Reliability",
    "10.1109/TR.1983.5221735",
    "Delayed S-shaped mean function",
)
EFFORT = Source(
    "A testing-effort dependent software reliability model and its application",
    ("Shigeru Yamada", "Hiroshi Ohtera", "Hiroyuki Narihisa"),
    1987,
    "Microelectronics Reliability",
    "10.1016/0026-2714(87)90469-0",
    "Weibull cumulative testing effort with exponential fault detection per unit effort",
)
CROW = Source(
    "Reliability Growth Analysis for Complex Systems",
    ("Larry H. Crow",),
    1974,
    "Reliability and Biometry",
    None,
    "Power law mean value function",
)
CROW_HANDBOOK = Source(
    "Reliability Growth Management",
    ("United States Department of Defense",),
    2011,
    "MIL-HDBK-189C",
    None,
    "Crow-AMSAA model, power law mean value function",
)


GOEL = Source(
    "Software Reliability Models: Assumptions, Limitations, and Applicability",
    ("Amrit L. Goel",),
    1985,
    "IEEE Transactions on Software Engineering",
    "10.1109/TSE.1985.232177",
    "Generalized time-domain NHPP",
)
DUANE = Source(
    "Learning Curve Approach to Reliability Monitoring",
    ("J. T. Duane",),
    1964,
    "IEEE Transactions on Aerospace",
    "10.1109/TA.1964.4319640",
    "Power-law growth background for the Crow process",
)
FAULT = Source(
    "Imperfect debugging models with fault introduction rate for software reliability assessment",
    ("Shigeru Yamada", "Koichi Tokuno", "Shunji Osaki"),
    1992,
    "International Journal of Systems Science",
    "10.1080/00207729208949452",
    "Linear increase of the fault content under imperfect debugging",
)


def _entry(key, name, expression, parameters, trends, tags, assumption, *sources):
    return CatalogEntry(
        key,
        name,
        expression,
        tuple(Parameter(*item) for item in parameters),
        ("event", "grouped"),
        trends,
        tags,
        (assumption,),
        sources,
    )


CATALOG = tuple(
    sorted(
        (
            _entry(
                "generalized_go",
                "广义 GO（Weibull）",
                "a*(-expm1(-b*t^c))",
                (("a", "最终期望失效数"), ("b", "累计检测尺度"), ("c", "检测形状")),
                ("GROWTH", "S_SHAPED"),
                ("s_shaped",),
                "Weibull 检测时间，缺陷总量有限。",
                GOEL,
                OKAMURA,
            ),
            _entry(
                "delayed_s",
                "Yamada 延迟 S 型",
                "a*(1-(1+b*t)*exp(-b*t))",
                (("a", "最终期望失效数"), ("b", "共同的阶段速率")),
                ("S_SHAPED",),
                ("s_shaped",),
                "检测经过两个同速率指数阶段。",
                DELAYED,
                OKAMURA,
            ),
            _entry(
                "erlang_3",
                "Erlang 三阶段检测",
                "a*(1-(1+b*t+(b*t)^2/2)*exp(-b*t))",
                (("a", "最终期望失效数"), ("b", "共同的阶段速率")),
                ("S_SHAPED",),
                ("s_shaped",),
                "Gamma 模型的形状固定为 3。",
                OKAMURA,
            ),
            _entry(
                "fault_linear",
                "线性故障引入",
                "a*(-expm1(-b*t))+c*(t+expm1(-b*t)/b)",
                (("a", "初始缺陷数量尺度"), ("b", "单位缺陷检测率"), ("c", "故障引入速率")),
                ("GROWTH", "STABLE", "DECAY"),
                ("imperfect_debugging", "fault_introduction"),
                "故障内容随测试时间线性增加，检测率保持恒定。",
                FAULT,
            ),
            _entry(
                "crow_amsaa",
                "Crow–AMSAA 幂律",
                "a*t^b",
                (("a", "均值尺度"), ("b", "幂指数")),
                ("GROWTH", "STABLE", "DECAY"),
                ("power_law",),
                "单一测试阶段服从幂律强度，累计均值不设有限上界。",
                CROW,
                CROW_HANDBOOK,
                DUANE,
            ),
            _entry(
                "pareto_nhpp",
                "Pareto II 检测",
                "a*(1-(1+b*t)^(-c))",
                (("a", "最终期望失效数"), ("b", "时间尺度的倒数"), ("c", "尾部指数")),
                ("GROWTH",),
                ("power_law",),
                "有限缺陷总量，未检测比例呈幂律尾部。",
                OKAMURA,
            ),
            _entry(
                "log_logistic",
                "对数 Logistic 检测",
                "a*t^c/(b+t^c)",
                (("a", "最终期望失效数"), ("b", "中位检测时间的 c 次幂"), ("c", "形状")),
                ("GROWTH", "S_SHAPED"),
                ("s_shaped",),
                "检测时间的对数服从 Logistic 分布。",
                OKAMURA,
            ),
            _entry(
                "gompertz_wait",
                "Gompertz 检测时间",
                "a*(-expm1(-b*expm1(c*t)))",
                (("a", "最终期望失效数"), ("b", "初始累计检测尺度"), ("c", "检测速率增长系数")),
                ("GROWTH", "S_SHAPED"),
                ("s_shaped",),
                "最小极值分布按非负时间条件化。",
                OKAMURA,
            ),
            _entry(
                "effort_exp",
                "指数测试投入模型",
                "a*(-expm1(b*expm1(-c*t)))",
                (("a", "潜在缺陷数"), ("b", "检测率乘总投入"), ("c", "投入衰减系数")),
                ("GROWTH",),
                ("testing_effort",),
                "投入速率按指数衰减，单位投入检测率恒定。",
                EFFORT,
            ),
            _entry(
                "effort_weibull",
                "Weibull 测试投入模型",
                "a*(-expm1(b*expm1(-c*t^d)))",
                (
                    ("a", "潜在缺陷数"),
                    ("b", "检测率乘总投入"),
                    ("c", "投入尺度"),
                    ("d", "投入形状"),
                ),
                ("GROWTH", "S_SHAPED"),
                ("testing_effort", "s_shaped"),
                "累计投入有上界，单位投入检测率恒定。",
                EFFORT,
            ),
        ),
        key=lambda item: item.key,
    )
)


SUMMARIES = {
    "generalized_go": "在 GO 模型上增加形状参数，失效强度可以先升后降。",
    "delayed_s": "故障先被发现、再被确认，失效先慢后快再放缓，累计曲线呈 S 型。",
    "erlang_3": "故障检测分成三个连续阶段，失效先慢后快再放缓，累计曲线呈 S 型。",
    "fault_linear": "测试中会以固定速率引入新故障，适合修复不完善的情况。",
    "crow_amsaa": "累计失效数按时间的幂增长，没有上限；b < 1 时可靠性在提高。",
    "pareto_nhpp": "各个故障被发现的快慢差别很大，后期仍会零星出现失效。",
    "log_logistic": "既能描述失效逐渐减少，也能描述先慢后快再放缓的 S 型趋势。",
    "gompertz_wait": "故障总数有限，检测率随测试时间按指数上升。",
    "effort_exp": "考虑测试投入，投入逐渐减少时，故障的发现也随之变慢。",
    "effort_weibull": "考虑测试投入，适合测试力度先增后减的项目。",
}
"""One plain sentence per catalog entry, shown next to the model."""


def find_equivalent(expression: str) -> CatalogEntry | None:
    """Catalog entry with the same mean function up to rewriting, if any."""
    signature = Formula(expression).equivalence_key()
    for entry in CATALOG:
        if Formula(entry.expression).equivalence_key() == signature:
            return entry
    return None


def match_catalog(kind: str, trend: str, tags: tuple[str, ...] = ()) -> tuple[CatalogEntry, ...]:
    """Sort compatible entries by two points per feature and one per trend match."""
    if kind not in ("event", "grouped") or set(tags).difference(FEATURES):
        raise ValueError("未知数据类型或需求标签")
    features = set(tags)
    return tuple(
        sorted(
            (item for item in CATALOG if kind in item.data_kinds),
            key=lambda item: (
                -2 * len(features.intersection(item.tags)) - (trend in item.trends),
                item.key,
            ),
        )
    )
