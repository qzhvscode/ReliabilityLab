"""ReliabilityLab 软件可靠性计算核心。

分层（上层只依赖下层，由 import-linter 在 CI 中强制检查，见 docs/adr/ADR-003）：

    展示层/编排  cli, experiment, report, viz
    验证层       validation, ensemble, decision
    算法层       solvers
    模型层       models
    数据层       data
    公共数值工具 numerics（不依赖任何业务子包）
"""

__version__ = "0.4.0"
