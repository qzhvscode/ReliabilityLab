# 第 07 周进度记录（2026-11-25 起）

> 版本：v0.9.0（里程碑目标，尚未打标签）。里程碑：[W7 文档与打磨](https://github.com/qzhvscode/ReliabilityLab/milestone/7)

## 1. 本周目标

- [x] 算法设计文档初稿
- [x] 一键启动、推荐缓存与界面文案
- [x] 规则化解读与开篇三问
- [x] 泄漏审计、组合对比与导出
- [x] 公式模型、准入测试和本机插件
- [x] 后台实验、上传向导、数据体检与端到端测试
- [ ] T7.6 进度记录待审、T7.7 报告预算排查、T7.8 课程报告初稿

## 2. 完成情况

| 任务 | PR / Commit | 状态 | 证据 |
|---|---|---|---|
| 算法设计文档初稿 | [#80](https://github.com/qzhvscode/ReliabilityLab/pull/80) `61ab8fd` | 已合并 | `docs/course/algorithm-design.md` |
| 一键启动、推荐缓存与界面文案 | [#81](https://github.com/qzhvscode/ReliabilityLab/pull/81) `3b49abb` | 已合并 | `api/tests/test_recommendation_cache.py` |
| 规则化解读与开篇三问 | [#82](https://github.com/qzhvscode/ReliabilityLab/pull/82) `e4aaba0` | 已合并 | `api/tests/test_insights_api.py` |
| 泄漏审计、组合对比与导出 | [#83](https://github.com/qzhvscode/ReliabilityLab/pull/83) `bc67cc8` | 已合并 | `api/tests/test_batch3_api.py` |
| 公式模型、准入测试和本机插件 | [#84](https://github.com/qzhvscode/ReliabilityLab/pull/84) `dc39292` | 已合并 | `api/tests/test_custom_models_api.py` |
| 后台实验、上传向导、数据体检与端到端测试 | [#85](https://github.com/qzhvscode/ReliabilityLab/pull/85) `b1332c2` | 已合并 | `api/tests/test_jobs_api.py、web/e2e/smoke.e2e.ts` |

## 3. 演示步骤（老师可现场复现）

在仓库根目录运行：

```powershell
$env:PYTHONPATH = "$PWD\core\src;$PWD\api"
.\.venv\Scripts\python.exe -m reliabilitylab.cli plugin check docs/examples/plugin_duane.py
```

对仓库内置的 Duane 插件运行准入检查，查看拟合、显式失败、复现性和预测分布等检查项。

## 4. 问题与思考（本人撰写）

> 本周遇到的技术问题、我的分析、最终的解决方式，以及我对相关原理的理解。

功能逐步接到 Web 工作台后，我发现最容易前后打架的地方反而是页面上的解读文字。如果前端自己拿几个字段写一套判断逻辑，后台一旦换了评分范围、零值处理或拟合状态，网页上的一句话可能还按旧口径在解释。因此这周的规则化解读与开篇三问（PR #82）统一由后端按当前实验的真实结果生成，前端只负责把结论、依据和限制原样呈现出来。耗时的多模型滚动实验也搬到了后台任务里（PR #85），保留运行、完成、取消、失败等实际状态，不用再让请求在前台干等甚至超时。

排查完整报告耗时超时的问题时，单跑一次根本定位不到瓶颈，而且同一份代码在不同时间复跑本身也会有波动。后来改成按阶段计时，才发现并不是求解器卡住了，而是两张已经生成好的滚动诊断图在流程里被重复渲染了一次（PR #88）。改成复用已有图表后，我没有只看到变快就收工，而是重新对照了 CSV、图片和 HTML 数值表，确认输出和修改前一致。这次排查让我体会到，做性能优化和修缺陷一样，先量清时间花在哪里，改完再用结果核对兜底，结论才靠得住。

把自定义公式和 Python 插件（PR #84）接进系统时，我也有点庆幸前面几周把口径抓得比较紧。一个扩展模型光“能跑出数字”远远不够，如果它悄悄修改输出、不报失败状态，或者同数据跑两遍结果不一致，整套对比实验就会跟着失真。所以我们给内置的 Duane 示例插件配了准入检查，逐项校验拟合、显式失败、复现性和预测分布。回头看从第 1 周一路搭到第 7 周，真正费心思的往往不是多实现一个模型或多画一张图，而是守住“数据口径一致、失败如实报告、每个数字都能追溯来源”这几条底线。

## 5. 决策记录

| 决策 | 备选方案 | 选择理由 |
|---|---|---|
| 后台实验 | 在请求内同步等待全部计算 | 复用实验编排，提供进度、取消和失败状态。 |

## 6. 风险与阻塞

- 后台任务驻留进程内存。全量报告预算排查与课程报告初稿仍待交付。

## 7. 下周计划

- 完成 T7.7 耗时排查与 T7.8 报告初稿，随后按任务卡推进功能和发布验收。
