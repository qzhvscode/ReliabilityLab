# 第 06 周进度记录（2026-11-16 至 2026-11-25）

> 版本：v0.6.0。里程碑：[W6 可靠性结论卡](https://github.com/qzhvscode/ReliabilityLab/milestone/6)

## 1. 本周目标

- [x] W6 任务卡
- [x] H4 可靠性结论卡与区间
- [x] 对比、诊断、剖面与结论卡 API
- [x] 对比与诊断页面
- [x] 发布决策结论卡页面
- [x] 剖面接口返回最大对数似然
- [x] 发布准备

## 2. 完成情况

| 任务 | PR / Commit | 状态 | 证据 |
|---|---|---|---|
| W6 任务卡 | [#72](https://github.com/qzhvscode/ReliabilityLab/pull/72) `9fdf3c4` | 已合并 | `docs/tasks/README.md` |
| H4 可靠性结论卡与区间 | [#73](https://github.com/qzhvscode/ReliabilityLab/pull/73) `45e5fdd` | 已合并 | `core/tests/unit/test_conclusion.py` |
| 对比、诊断、剖面与结论卡 API | [#74](https://github.com/qzhvscode/ReliabilityLab/pull/74) `78851e7` | 已合并 | `api/tests/test_pages_api.py` |
| 对比与诊断页面 | [#75](https://github.com/qzhvscode/ReliabilityLab/pull/75) `c15b987` | 已合并 | `web/src/test/G6.1-compare-diagnose.test.tsx` |
| 发布决策结论卡页面 | [#76](https://github.com/qzhvscode/ReliabilityLab/pull/76) `ac0ae8b` | 已合并 | `web/src/test/G6.2-conclusion.test.tsx` |
| 剖面接口返回最大对数似然 | [#78](https://github.com/qzhvscode/ReliabilityLab/pull/78) `9555c11` | 已合并 | `web/src/utils/profileCurveChart.ts` |
| 发布准备 | [#79](https://github.com/qzhvscode/ReliabilityLab/pull/79) `8c59bc2` | 已合并 | `v0.6.0 标签` |

## 3. 演示步骤（老师可现场复现）

在仓库根目录运行：

```powershell
$env:PYTHONPATH = "$PWD\core\src;$PWD\api"
.\.venv\Scripts\python.exe -m reliabilitylab.cli conclude sys1 --model go --mission 1000 --bootstrap 20
```

查看剩余故障、可靠度、测试时长与区间。

## 4. 问题与思考（本人撰写）

> 本周遇到的技术问题、我的分析、最终的解决方式，以及我对相关原理的理解。

（待本人撰写）

## 5. 决策记录

| 决策 | 备选方案 | 选择理由 |
|---|---|---|
| 可靠性结论 | 只给点估计 | 同时展示估计区间与无法达到目标等状态。 |

## 6. 风险与阻塞

- 置信区间反映模型及估计的不确定性。目标不可达或拟合失败时按原状态报告。

## 7. 下周计划

- 完善启动流程、结果解读、数据体检、后台作业与端到端测试。
