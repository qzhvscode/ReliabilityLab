# 第 05 周进度记录（2026-11-14 至 2026-11-16）

> 版本：v0.5.0。里程碑：[W5 模型推荐与预测质量诊断](https://github.com/qzhvscode/ReliabilityLab/milestone/5)

## 1. 本周目标

- [x] W5 任务卡
- [x] H2 四步模型推荐
- [x] H3 预测质量诊断
- [x] 似然曲面与剖面区间
- [x] Web 所需 API 契约
- [x] Web 数据与建模工作台
- [x] AIC 可比性修复
- [x] 发布准备

## 2. 完成情况

| 任务 | PR / Commit | 状态 | 证据 |
|---|---|---|---|
| W5 任务卡 | [#59](https://github.com/qzhvscode/ReliabilityLab/pull/59) `cccde73` | 已合并 | `docs/tasks/README.md` |
| H2 四步模型推荐 | [#60](https://github.com/qzhvscode/ReliabilityLab/pull/60) `0f453bc` | 已合并 | `core/tests/unit/test_recommend.py` |
| H3 预测质量诊断 | [#61](https://github.com/qzhvscode/ReliabilityLab/pull/61) `6ba4737` | 已合并 | `core/tests/unit/test_diagnostics.py` |
| 似然曲面与剖面区间 | [#62](https://github.com/qzhvscode/ReliabilityLab/pull/62) `7ba86d2` | 已合并 | `core/tests/unit/test_profile.py` |
| Web 所需 API 契约 | [#63](https://github.com/qzhvscode/ReliabilityLab/pull/63) `1fb1174` | 已合并 | `docs/api/openapi.yaml` |
| Web 数据与建模工作台 | [#64](https://github.com/qzhvscode/ReliabilityLab/pull/64) `b04e08c` | 已合并 | `web/src/test/G5.2-modeling.test.tsx` |
| AIC 可比性修复 | [#66](https://github.com/qzhvscode/ReliabilityLab/pull/66) `d3c28e1` | 已合并 | `core/tests/unit/test_recommend.py` |
| 发布准备 | [#67](https://github.com/qzhvscode/ReliabilityLab/pull/67) `72cb692` | 已合并 | `v0.5.0 标签` |

## 3. 演示步骤（老师可现场复现）

在仓库根目录运行：

```powershell
$env:PYTHONPATH = "$PWD\core\src;$PWD\api"
.\.venv\Scripts\python.exe -m reliabilitylab.cli recommend sys1
```

显示趋势、数据条件、推荐模型与理由。

## 4. 问题与思考（本人撰写）

> 本周遇到的技术问题、我的分析、最终的解决方式，以及我对相关原理的理解。

这周把 H2 模型推荐接上真实后端后，审查 sys1 的详情页时发现 AIC 表把 ARIMA（2221.7）和 MO（1941.9）、JM（1951.5）、GO（1954.7）、ISS（1956.7）排在了一起。一开始我觉得它排在最后、没影响首选结论就算了，后来想明白这其实是个口径问题：JM、GO、MO、ISS 的似然都建在同一份失效时刻序列（含删失尾段）上，彼此可以比较；ARIMA 的似然却建在可能差分后的高斯间隔序列上，差分后连样本数都会变，根本不在同一个尺度上。换一组数据它完全可能误排到前面。所以改成了只在同一似然族内做 AIC 排序（事件数据比 JM、GO、MO、ISS，分组数据比 GO、ISS），ARIMA 仍然照常拟合、记录状态并保留在推荐备选里，只在说明中单独标明它不参与 AIC 比较。

做完 H3 预测质量诊断后，我对“模型好不好”也有了更立体的认识。之前主要看 MAE、RMSE 这类点误差，u-plot、y-plot 和序贯似然比（PLR）看的则是整个预测分布。在 sys1（n₀ = 68）上，JM（D = 0.209，p = 0.004）和 GO（D = 0.183，p = 0.018）的 u-plot 都显著偏乐观，说明实测间隔普遍比模型预期的短；MO 的 D 只有 0.087（p = 0.65），对 GO 的 PLR 终值达到 +6.52。更有意思的是 ARIMA：它的 MAE 排第二（789.79）、AE 甚至是最好（2.9812），但 u-plot 方向偏悲观，对 GO 的 PLR 掉到 −59.65，说明正态近似在这条长尾序列上并不贴切。这也提醒我，写分析时不能挑一个好看的指标下结论，点误差和分布校准回答的本来就不是同一个问题；另外 GO 和 ISS 的预测分布存在亏损，u 的上限小于 1，按原值保留而不归一化，才能如实体现“模型认为还有概率不会再失效”。

搭 Web 数据与建模页时，还改掉了一个看着方便、其实风险很大的设计：开发模式下如果 `/health` 连不上后端，前端原本会自动切到模拟数据，而且页面上没有明显提示。真忘开后端时，界面上会摆出一整套像模像样的参数和推荐理由，很容易把自己也骗过去。后来改成只有显式设置 `VITE_MOCK=true` 才启用模拟数据并常驻顶部横幅，后端不通就老老实实报错；数值展示也避免了统一的 `toFixed(2)`，防止 sys1 的 b ≈ 3.48e−5 这类小参数直接被显示成 0.00。

## 5. 决策记录

| 决策 | 备选方案 | 选择理由 |
|---|---|---|
| AIC 比较 | 混合不同似然口径统一排名 | 只在可比的似然族内比较。 |

## 6. 风险与阻塞

- 模型推荐是建模入口，仍需用同口径评测结果验证。

## 7. 下周计划

- 推进 H4 可靠性结论卡与置信区间，并接入对比、诊断和结论页面。
