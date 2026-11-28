# 第 04 周进度记录（2026-11-13 至 2026-11-14）

> 版本：v0.4.0。里程碑：[W4 课程基础版](https://github.com/qzhvscode/ReliabilityLab/milestone/4)

## 1. 本周目标

- [x] 任务卡与验收范围
- [x] 预测分布与四种组合模型
- [x] 残差检验与课件四类图
- [x] H5 泄漏审计与组合有效点处理
- [x] 一键 HTML 报告
- [x] 课程基础版发布准备

## 2. 完成情况

| 任务 | PR / Commit | 状态 | 证据 |
|---|---|---|---|
| 任务卡与验收范围 | [#47](https://github.com/qzhvscode/ReliabilityLab/pull/47) `f48e398` | 已合并 | `docs/tasks/W4_GPT_任务卡.md` |
| 预测分布与四种组合模型 | [#48](https://github.com/qzhvscode/ReliabilityLab/pull/48) `be01b23` | 已合并 | `core/tests/unit/test_ensemble.py` |
| 残差检验与课件四类图 | [#49](https://github.com/qzhvscode/ReliabilityLab/pull/49) `4158519` | 已合并 | `core/tests/integration/test_report_run.py` |
| H5 泄漏审计与组合有效点处理 | [#50](https://github.com/qzhvscode/ReliabilityLab/pull/50) `9fcebaf` | 已合并 | `docs/research/leakage-audit.md` |
| 一键 HTML 报告 | [#51](https://github.com/qzhvscode/ReliabilityLab/pull/51) `fcb80c4` | 已合并 | `core/tests/integration/test_report_run.py` |
| 课程基础版发布准备 | [#52](https://github.com/qzhvscode/ReliabilityLab/pull/52) `a0186b4` | 已合并 | `v0.4.0 标签` |

## 3. 演示步骤（老师可现场复现）

在仓库根目录运行：

```powershell
$env:PYTHONPATH = "$PWD\core\src;$PWD\api"
.\.venv\Scripts\python.exe -m reliabilitylab.cli audit leakage ntds --n-train 26 --n-test 5 --tail 4 --models jm,go,mo
```

在固定的 NTDS 切分上查看四种权重与三种信息使用方式的结果。

## 4. 问题与思考（本人撰写）

> 本周遇到的技术问题、我的分析、最终的解决方式，以及我对相关原理的理解。

（待本人撰写）

## 5. 决策记录

| 决策 | 备选方案 | 选择理由 |
|---|---|---|
| 动态组合权重 | 使用测试段总误差 | 使用预测时已知的历史误差，泄漏口径仅供审计。 |

## 6. 风险与阻塞

- 组合结果的比较取决于预测覆盖和评分窗口，展示时需同时说明。

## 7. 下周计划

- 推进 H2 推荐、H3 预测质量诊断与 Web 数据和建模页面。
