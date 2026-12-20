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

这周对照课件示例工程做组合模型时，我发现它把测试段真值直接传给了权重函数，序列似然比分支甚至先用当步真值更新累计误差，再用更新后的权重预测当步。这种做法在演示时很讨喜，因为组合结果看起来“总是比较稳”，但实际上是在先看答案再分配权重。做完 H5 泄漏审计才看得更清楚：在固定的 sys1（100/36）、NTDS（26/5）、sys3（25/13）三个窗口上，用测试段定权（A）在全部 9 次非平凡比较里都比同方法的无泄漏做法（B、C）误差更低；而且三组里只有 sys3 的均方误差倒数法（MAE 2815.29）比最优单模型 MO（2844.12）低了 1.0%，sys1 上 A 的序列似然比（1036.92）反而落后最优单模型 ARIMA（1030.14），NTDS 也没超过单模型。因此我们让 A、B、C 共用同一套权重公式、只改信息来源，A 仅留在泄漏审计里作对照，正式组合只允许用训练段验证尾段定权，或者在滚动过程中等实测到达后再更新下一步权重。

写权重公式时还遇到一个容易忽略的问题：各模型在测试段上能给出有效预测的点差得很远，比如 sys1 的 36 个测试点里 JM 只有 6 个，sys3 的 13 个点里 GO 和 ISS 只有 2 个，NTDS 上 ISS 只有 1 个。如果误差项直接按总和累加，缺预测点的成员会因为求和项少而显得误差更小，白白拿到更高权重。后来改成按每个成员的有效点取平均，同时选“最优单模型”基准时加上覆盖率 ≥ 50% 的门槛，并把覆盖率一并写进输出表里。这样至少不会把“只在容易的点上预测”误当成“预测得更准”。

等权法不依赖任何数据，在 A、B、C 三种口径里结果完全相同，正好被我拿来当流程自检：只要等权行出现差异，就说明管道本身有问题而不是泄漏。另一个感受是，动态无泄漏（C）在 sys1 上明显好于静态验证尾段（B），比如序列似然比的 MAE 从 2873.90 降到了 1096.44。这让我意识到前段的误差排序未必能直接搬到后段，真正符合测试场景的做法还是不看未来、边走边调。

## 5. 决策记录

| 决策 | 备选方案 | 选择理由 |
|---|---|---|
| 动态组合权重 | 使用测试段总误差 | 使用预测时已知的历史误差，泄漏口径仅供审计。 |

## 6. 风险与阻塞

- 组合结果的比较取决于预测覆盖和评分窗口，展示时需同时说明。

## 7. 下周计划

- 推进 H2 推荐、H3 预测质量诊断与 Web 数据和建模页面。
