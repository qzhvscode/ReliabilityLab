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

这周把可靠性结论卡做了出来，终于能直接回应课件开篇的那几个问题：还剩多少错误、现在失效多快、任务期间有多可靠、还要测多久。但跑完 sys1 上 GO 的示例（任务时长 1000、目标可靠度 0.9、bootstrap 200 次）后，最让我警醒的是“达标还需的测试时间”：点估计是 18836.5，delta 区间却跨了 6450.03 到 55009.8，参数 bootstrap 区间甚至从 609.487 到 42760.5。如果只报一个点估计，很容易被误读成一个确定的发布工期；把区间摆出来才能看清，GO 里的 a 和 b 本身高度相关，参数稍微波动一点，反推出来的测试时间就会差出几十倍。所以展示结论卡时，必须把模型假设、时间口径、目标可靠度和区间一起说清楚。

实现参数 bootstrap 和求根时，踩到了一个很隐蔽的统计坑：有些模拟样本重拟合后，无论怎么延长测试都达不到目标可靠度（τ = ∞）。如果把这些样本当作“失败/缺失”直接丢掉，算出来的 97.5% 上分位就会被系统性地拉低，结论反而偏乐观。后来改成把“达不到”按 +∞ 放进分布右尾一起排分位，只要达不到的组超过有效组的 2.5%，上端就标成不存在；求根扩张到上限仍不变号时也同样返回无解，不拿上限冒充结果。剖面似然曲线（PR #78）也是一样的道理：曲线在展示范围内没穿过阈值线，就按接口返回的状态说明端点缺失，不能把横轴最右端读成置信上限。

计算 delta 区间时沿用了第 2 周的经验，在对数参数空间里做中心差分，避免在 b ≈ 3.48e−5 这种量级上扰动过大；任务可靠度放在 logit 尺度上构造区间，防止跑出 [0, 1]。同时，MO 的均值函数无上界，剩余错误数直接写“不适用”；已经达标（τ = 0）或变换后跨度超过 12 个数量级的退化区间也不强行输出没意义的数字。做完这周我更觉得，很多看起来繁琐的边界处理，本质上都是在老老实实区分“目前没算准”“数学上达不到”和“模型里本来就不存在”这几种状态。

## 5. 决策记录

| 决策 | 备选方案 | 选择理由 |
|---|---|---|
| 可靠性结论 | 只给点估计 | 同时展示估计区间与无法达到目标等状态。 |

## 6. 风险与阻塞

- 置信区间反映模型及估计的不确定性。目标不可达或拟合失败时按原状态报告。

## 7. 下周计划

- 完善启动流程、结果解读、数据体检、后台作业与端到端测试。
