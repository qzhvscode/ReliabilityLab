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

（待本人撰写）

## 5. 决策记录

| 决策 | 备选方案 | 选择理由 |
|---|---|---|
| 后台实验 | 在请求内同步等待全部计算 | 复用实验编排，提供进度、取消和失败状态。 |

## 6. 风险与阻塞

- 后台任务驻留进程内存。全量报告预算排查与课程报告初稿仍待交付。

## 7. 下周计划

- 完成 T7.7 耗时排查与 T7.8 报告初稿，随后按任务卡推进功能和发布验收。
