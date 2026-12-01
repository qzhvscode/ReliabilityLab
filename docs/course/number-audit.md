# T8.1 数字核对记录

计算基线为 `8685e77`。依据[复现索引](report-sources.md)重跑全部实验，从 CSV 与命令输出取得核对数据。逐份运行 T7.14 数字核对器，JSON 记录每处文字的原始位置、行号、有效位数和匹配来源。

| 文档 | 数字出现次数 | 强匹配 | 弱匹配 | 未匹配 |
|---|---:|---:|---:|---:|
| [report.md](report.md) | 225 | 115 | 88 | 22 |
| [algorithm-design.md](algorithm-design.md) | 147 | 4 | 123 | 20 |
| [week-01.md](../progress/week-01.md) | 73 | 8 | 61 | 4 |
| [week-02.md](../progress/week-02.md) | 57 | 8 | 46 | 3 |
| [week-03.md](../progress/week-03.md) | 107 | 14 | 84 | 9 |
| [week-04.md](../progress/week-04.md) | 32 | 2 | 29 | 1 |
| [week-05.md](../progress/week-05.md) | 36 | 2 | 32 | 2 |
| [week-06.md](../progress/week-06.md) | 36 | 3 | 30 | 3 |
| [week-07.md](../progress/week-07.md) | 26 | 1 | 25 | 0 |
| [questions.md](defense/questions.md) | 19 | 4 | 15 | 0 |
| 合计 | 758 | 161 | 533 | 64 |

核对器按书写精度查找数值，无法判断语义上是否来自同一指标或数据集。两位及以下有效数字的匹配仍需人工核对。报告正文的指标及结论卡字段按数据集、模型、行键和列复核，保留来源索引，实验数值在显示精度下与初稿一致。测试数量以本次主分支 CI 更新。

## 机器核对之外的凭据

| 项目 | 复核依据 |
|---|---|
| 报告中的未匹配项 | 教材式号与课程年份。按[教材核对报告](../research/textbook-verification.md)及[固定引用索引](report-sources.md#教材式号与固定引用)查验。 |
| 算法设计中的比例与剖面截止差 | 拟合验证尾段比例及最少点数见 `TimeSeriesTuner` 的实现，bootstrap 失败阈值见 `BOOTSTRAP_WARN_SHARE`。似然下降 1.920729 由 `chi2.ppf(0.95, 1) / 2` 得到。[寻优实现](../../core/src/reliabilitylab/solvers/tuning.py) · [结论卡](../../core/src/reliabilitylab/decision/conclusion.py) · [剖面实现](../../core/src/reliabilitylab/validation/profile.py) |
| 第 1–3 周测试计数 | 第 1 周 CI 为 52 通过、1 跳过，已更正记录。第 2 周 98 通过，第 3 周 Core 171、API 19 通过。[W1 CI](https://github.com/qzhvscode/ReliabilityLab/actions/runs/40979651485) · [W2 CI](https://github.com/qzhvscode/ReliabilityLab/actions/runs/41765544251) · [W3 CI](https://github.com/qzhvscode/ReliabilityLab/actions/runs/43433240434) |
| 历史参数、教材值与数值格式 | 第 2 周的 SYS1 标准误比较来自 PR #15 原算例，教材 JM 参照值按 E3 查验。第 3 周的 AR(1) 系数 0.558 来自 PR #25 的仿真。sys1 两个 RMSE 的差约为 4×10⁻⁵，可用两行未舍入 CSV 值相减。[#15](https://github.com/qzhvscode/ReliabilityLab/pull/15) · [教材 E3](../research/textbook-verification.md) · [#25](https://github.com/qzhvscode/ReliabilityLab/pull/25) |
| 进度记录其余弱匹配与未匹配项 | 日期、PR/提交片段、端口、SHA-256 等标识及历史运行设定，分别查 Git 历史、当周来源与命令。第 3 周记下的约 40 秒是当时环境的历史观察，本次不以它作为性能验收。 |

本次复核保留了各周“问题与思考”的原文。重新运行[全量命令](report-sources.md#全量数字核对)可生成逐处 JSON 和汇总。
