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

（待本人撰写）

## 5. 决策记录

| 决策 | 备选方案 | 选择理由 |
|---|---|---|
| AIC 比较 | 混合不同似然口径统一排名 | 只在可比的似然族内比较。 |

## 6. 风险与阻塞

- 模型推荐是建模入口，仍需用同口径评测结果验证。

## 7. 下周计划

- 推进 H4 可靠性结论卡与置信区间，并接入对比、诊断和结论页面。
