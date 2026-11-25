"""示例插件：Duane / Crow 幂律 NHPP，m(t) = a·t^b，有闭式极大似然解。

检查：rlab plugin check docs/examples/plugin_duane.py
启用：把文件放进一个目录，并把环境变量 RLAB_PLUGIN_DIR 设为该目录后启动后端。
插件会以你的权限执行代码，只加载你信任的文件。
"""

import math

import numpy as np

from reliabilitylab.data.contracts import EventData
from reliabilitylab.models.base import EstimationIssue, EstimationProblem, FitStatus, ModelCard
from reliabilitylab.models.nhpp import NHPP


class Duane(NHPP):
    name = "DUANE"

    def estimation_problem(self, data):
        if not isinstance(data, EventData):
            raise ValueError("只支持事件数据")
        n, end = data.n, float(data.end_time)
        times = np.asarray(data.times, dtype=float)
        if n < 3 or np.any(times <= 0):
            raise EstimationIssue(FitStatus.FAILED, "至少需要 3 个失效，且失效时刻须为正")

        def nll(v):
            a, b = v
            if a <= 0 or b <= 0:
                return math.inf
            logs = n * math.log(a * b) + (b - 1) * np.log(times).sum()
            return float(a * end**b - logs)

        def profile():
            spread = float(np.log(end / times).sum())
            if spread <= 0:
                raise EstimationIssue(FitStatus.NOT_IDENTIFIABLE, "失效全部集中在截止时刻")
            b = n / spread
            return np.array([n / end**b, b])

        start = np.array([n / end, 1.0])
        bounds = ((1e-300, math.inf), (1e-12, math.inf))
        return EstimationProblem(("a", "b"), nll, start, bounds, profile=profile)

    def mean_value(self, t):
        p = self._params()
        if t < 0:
            raise ValueError("time must be nonnegative")
        return p["a"] * t ** p["b"]

    def intensity(self, t):
        p = self._params()
        if t < 0:
            raise ValueError("time must be nonnegative")
        if t == 0:
            return math.inf if p["b"] < 1 else p["a"] * p["b"] * 0.0 ** (p["b"] - 1)
        return p["a"] * p["b"] * t ** (p["b"] - 1)

    def inverse_mean(self, count):
        p = self._params()
        return (count / p["a"]) ** (1 / p["b"])

    def describe(self):
        return ModelCard(
            self.name,
            "Duane / Crow 幂律 NHPP",
            "classical",
            ("NHPP，强度为时间的幂函数",),
            {"均值": "a·t^b", "强度": "a·b·t^(b−1)"},
            {"a": "尺度", "b": "形状；小于 1 为可靠性增长"},
        )


MODELS = {"duane": Duane}
