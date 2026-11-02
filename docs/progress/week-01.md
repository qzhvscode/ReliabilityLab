# 第 01 周进度记录（2026-10-28 起）

> 版本 tag：`v0.1.0`　里程碑：W1 v0.1.0 数据层与趋势检验（已完成）

## 1. 本周目标

- [x] 仓库骨架、协作规范、CI（T1.0）
- [x] 数据契约与读取（T1.1）
- [x] 真实数据集提取（T1.2）
- [x] 趋势检验、EDA 与命令行（T1.3）
- [x] 数据集最终选定（`docs/research/dataset-selection.md`）
- [x] 额外完成：教材算例核对、第 2 周任务卡

## 2. 完成情况

| 任务 | PR / Commit | 状态 | 证据 |
|---|---|---|---|
| T1.0 仓库骨架、AGENTS.md、CI、Issue/PR 模板 | `8bb48b4` | 完成 | CI 运行 ruff、ruff format、import-linter、pytest |
| ADR-004 零失效间隔与相同失效时刻 | #6 `5d047b6` | 完成 | sys1 第 33、61、104 个间隔为 0，保留并记录到日志 |
| T1.1 数据契约与数据读取 | #5 `050cc2f` | 完成 | `test_data_contracts.py`、`test_data_io.py` |
| T1.2 提取 Rsrat 数据并建立注册表 | #7 `57df73b` | 完成 | 33 个数据集，SHA-256 校验；`rlab data list` |
| T1.3 趋势检验、EDA 与批量筛选 | #8 `9e8a9c8` | 完成 | `rlab data inspect sys1` 生成 4 张图；`docs/research/screening.csv` |
| 数据集筛选报告定稿 | #9 `d750876` | 完成 | `docs/research/dataset-selection.md` |
| 教材算例核对与第 2 周任务卡 | #13 `632d491` | 完成 | `docs/research/textbook-verification.md`，勘误 E1–E5 |

测试：53 项全部通过；import-linter 两条契约均为 KEPT；main 分支 CI 通过。

## 3. 演示步骤（老师可现场复现）

```bash
pip install -e "core[dev]"
rlab data list                         # 33 个真实失效数据集
rlab data inspect sys1 --out reports/  # CPU 时间间隔：GROWTH，u = −9.11
rlab data inspect sys1g --out reports/ # 同一系统按工作日分组：S_SHAPED
rlab data inspect tohma --out reports/ # 典型 S 型：峰值 9.18，峰后 u = −15.9
rlab data screen                       # 33 个数据集的趋势汇总表
cd core && pytest -q && lint-imports
```

## 4. 问题与思考（本人撰写）

> 本周遇到的技术问题、我的分析、最终的解决方式，以及我对相关原理的理解。

<!-- 请本人撰写。可参考的素材：
1. SYS1 中有 3 个零失效间隔：为什么不能抖动或删除（ADR-004）。
2. Laplace 趋势检验：u 的正负代表什么；为什么最初的 S 型判定规则会误判，最后怎样用“峰后单独检验”加模拟校准（HPP 误判率 ≤ 0.4%）解决。
3. sys1 与 sys1g 结论相反：CPU 时间与日历时间，体现 Musa 的“执行时间”观点。
4. 教材核对：表 5.1 第 28 个间隔的印刷错误，以及表 6.4 被预测点参与拟合的问题。
-->

## 5. 决策记录

| 决策 | 备选方案 | 选择理由 |
|---|---|---|
| 单仓库 + Python 核心库，Web 分期实现（ADR-001） | 直接开发 Web 系统 | 核心算法先保证正确，可以被测试和复现；Web 只做展示层 |
| 数据库选 MySQL 8（ADR-002） | SQLite、PostgreSQL | 本机已有 MySQL，演示在本机；ORM 单元测试使用 SQLite |
| 五层架构 + 依赖倒置（ADR-003） | 模型直接调用求解器 | 课件要求上层只依赖下层，由 import-linter 在 CI 中强制检查 |
| 零间隔保留并记录（ADR-004） | 抖动、删除、合并 | 不篡改原始数据；在 AE 和对数变换处单独处理 |
| 主数据源：Musa 数据（Rsrat，MIT 许可） | 只用教材算例 | 真实数据、样本量足够、许可清楚；教材 NTDS 只用于校准 |
| S 型判定：峰后段单独做 Laplace 检验 | 峰值后下降至少 z | 模拟显示后者在 n = 300 时误判率达 19%，前者 ≤ 0.4% |

## 6. 风险与阻塞

- 教材 JM 参数（p85）无法复现。已记录为勘误 E3，第 2 周的测试以复算值为准。
- 待核实：Musa 数据单位“秒”的原始出处（V1）、ss 系列的分钟级记录精度（V2）、Tohma 的原始文献（V3）。
- GM(1,1) 教材算例尚未找到原页，需在第 3 周前确认。

## 7. 下周计划（W2 v0.2.0 经典模型与教材校准）

- T2.1 模型层接口、MLE 求解器、五项指标（教材式 6.1–6.5）（#10）
- T2.2 JM、GO、MO 三个模型，NTDS 黄金测试（#11）
- T2.3 课件榜（留出评测）、教材表 6.4 复现模式、拟合曲线与预测对比图（#12）
- 演示目标：NTDS 上三个模型的参数与教材一致，并给出第 27–31 个失效的预测和五项指标对照表
