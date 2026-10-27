# AGENTS.md — 所有 AI 协作者开工前必读

本仓库由一名学生（项目负责人）与三个 AI 协作开发。**仓库内的文档是唯一的共享上下文**，不要依赖聊天记录。开始任何任务前，按顺序阅读：

1. 本文件
2. `docs/rfc/RFC-001_总体方案与路线图.md`（总体方案，尤其第 3、4、5 节）
3. `docs/adr/` 下全部 ADR
4. 你被分配的任务卡（`docs/tasks/`）

## 1. 角色与目录权限

| 角色 | 职责 | 可以修改的目录 |
|---|---|---|
| **用户**（项目负责人） | 范围决策、转交任务卡、验收、合并 `main`、对老师汇报 | 全部 |
| **Claude**（主控） | 方案、ADR、任务卡、PR 审查、进度与创新方向 | `docs/`、`.github/`、`AGENTS.md`、`README.md`、仓库配置 |
| **GPT**（后端与算法） | Python 计算核心、数据集脚本、FastAPI、MySQL、测试 | `core/`、`api/`、`datasets/`、`docs/model-spec/` |
| **Gemini**（前端） | React 工作台、ECharts 可视化、前端测试 | `web/` |

- 需要修改别人目录时：在 PR 描述中说明理由，由 Claude 审查。
- 接口（REST / TypeScript 类型）变更：先改 `docs/api/openapi.yaml`，审查通过后再实现。

## 2. 工作流程

1. **一张任务卡 = 一个分支 = 一个 PR。** 分支名：`feat/<卡号>-<简述>`、`fix/<卡号>-<简述>`、`docs/<简述>`，例如 `feat/T1.2-dataset-extraction`。
2. 从最新的 `main` 拉分支，完成后开 PR 到 `main`，填写 PR 模板。
3. CI 必须通过。Claude 审查后，由用户合并。**不要直接推送 `main`，不要强制推送。**
4. Commit 使用 Conventional Commits：`feat(core): ...`、`fix(models): ...`、`test(golden): ...`、`docs(progress): ...`、`chore(ci): ...`。
5. 如果你无法直接操作仓库：按"文件路径 + 完整文件内容"或统一 diff 格式输出全部改动，用户会代为提交。

## 3. 科学正确性红线（违反任何一条，PR 不予合并）

1. **不得静默修饰计算结果。** 不允许为了"看起来合理"而截断、填充、强制单调或替换模型输出。图表可以限制坐标轴范围，但参与指标计算的值必须是模型的原始输出。
2. **计算失败必须显式报告。** 优化不收敛、参数落在边界、参数不可辨识、预测为无穷大时，返回对应状态（`NOT_CONVERGED / AT_BOUNDARY / NOT_IDENTIFIABLE / FAILED` 等）和原因，不得照常输出。
3. **时间序列不得打乱顺序。** 训练 / 验证 / 测试只能按时间切分。
4. **测试段不得参与任何选择。** 超参数、组合权重、模型选择只能用训练段或验证段。动态权重在时刻 i 只能使用 i 之前的信息。
5. **不同预测目标不得混排。** 累计失效数、失效间隔、可靠度是不同对象，指标必须针对同一目标、同一窗口、同一单位比较。
6. **不得修改原始数据。** 异常值只标记，不删除、不替换。合成数据必须明确标注为合成。
7. **公式以教材为准。** 实现与 `docs/model-spec/` 中的公式一一对应，并在 docstring 中注明教材式号。
8. 所有随机过程固定种子，种子写入实验记录。

## 4. 代码规范

- Python 3.12，类型注解齐全，公共接口写 docstring（说明参数、返回值、异常）。
- `ruff check core` 和 `ruff format --check core` 必须通过。
- **五层架构依赖方向**由 import-linter 强制检查（见 `docs/adr/ADR-003`）：`data` ← `models` ← `solvers` ← `validation / ensemble / decision` ← `cli / experiment / report / viz`。下层不得导入上层。
- 数据路径不硬编码，通过参数或配置传入。
- 新增第三方依赖需在 PR 中说明理由。
- 密码、令牌等敏感信息只放 `.env`（已被 gitignore），参考 `.env.example`。

## 5. 测试要求

| 类型 | 位置 | 要求 |
|---|---|---|
| 单元测试 | `core/tests/unit/` | 每个公共函数至少覆盖正常路径和一个失败路径 |
| 黄金测试 | `core/tests/golden/` | 教材算例；注明教材页码、期望值和容差 |
| 集成测试 | `core/tests/integration/` | 真实数据集上跑通完整流程 |

本地运行：

```bash
pytest core --cov=reliabilitylab
ruff check core && ruff format --check core
lint-imports --config core/pyproject.toml
```

## 6. 完成定义（Definition of Done）

- [ ] 任务卡中的验收条件全部满足
- [ ] 测试覆盖新增逻辑，CI 通过
- [ ] 关键算法有黄金算例或参考实现对照
- [ ] 计算失败时不会产生看似可信的结果
- [ ] 必要的文档（docstring、model-spec、README）已更新
- [ ] PR 经 Claude 审查、用户批准后合并
