# 第 5 周任务卡：Web 工作台的数据页与建模页（交给 Gemini）

> 发布：Claude（主控）　执行：Gemini　批准合并：用户
> 本周目标（RFC 第 6 节 W5）：Web 端可以**导入数据并运行模型**。第 6 周再做对比页、诊断页和结论卡页。
>
> 开工前请阅读：
> - `AGENTS.md`：尤其第 1 节的目录权限、第 2 节的流程、第 3 节的科学正确性红线；
> - `web/README.md`；
> - `docs/api/openapi.yaml`：现有 8 个接口；
> - `docs/tasks/W5_GPT_任务卡.md` 的 T5.4 一节：本周新增的接口约定。
>
> 与本卡冲突时以本卡为准，并在 PR 中指出。

## 通用约定

- **只修改 `web/`**。需要接口变化时，在 PR 中提出，由 Claude 审查后交给 GPT，不要自己改 `api/`、`core/` 或 `docs/api/`。
- 一张卡一个分支、一个 PR，从最新的 `main` 拉分支；Conventional Commits，例如 `feat(web): ...`；提交和 PR 不加 AI 署名；不推送 main，不强制推送。
- 如果你不能直接操作仓库，按“文件路径 + 完整内容”输出全部文件，用户会代为提交。
- **前端只展示后端算出的结果**：不在前端计算、平滑、截断、插值或“修正”任何科学数值，包括参数、指标、预测值、Laplace 统计量和推荐结论。
  - 允许的处理：格式化显示（保留有效数字）；把观测画成累计失效阶梯线（第 i 次失效时刻纵坐标为 i）。
  - `null`、非有限值和非 OK 的状态要**显式显示**：写“无”并给出原因。不得画成 0，也不得跳过不提。
- CI（`.github/workflows/ci.yml` 的 web 任务）会依次运行 `npm ci`、`npm run lint`、`npm run typecheck`、`npm test`、`npm run build`，五个脚本都要有，且都必须通过。Node 22。

## 技术栈

- Vite + React 18 + TypeScript（strict）+ Apache ECharts 5 + react-router 6；
- 数据请求可以用 TanStack Query 5；
- 测试用 Vitest + Testing Library + MSW 2；
- 类型由 `openapi-typescript` 从 `../docs/api/openapi.yaml` 生成：脚本 `npm run gen:api`，生成文件要提交；
- API 地址取环境变量 `VITE_API_BASE`，默认 `http://127.0.0.1:8000`。后端的 CORS 已允许 `localhost:5173`；
- 界面用中文，风格简洁，不强制使用组件库。如果引入组件库，在 PR 中说明理由和打包体积。

## 接口约定（T5.4 实现；合并前用 MSW 模拟）

现有接口：`/health`、`/datasets`、`/datasets/{name}`、`/models`、`POST /experiments`、`GET /experiments`、`/experiments/{id}`、`/experiments/{id}/predictions`。

本周新增接口（最终以 T5.4 合并后的 openapi.yaml 为准，届时重新运行 `gen:api` 并修正类型）：

```text
POST /datasets   multipart: file(CSV), name, data_kind(interfailure_times|failure_times|grouped_counts), unit, end_time?
                 → 201 DatasetDetail；409 重名；413 文件过大；422 校验失败（detail 中有原因）

GET /datasets/{name}/observations
  { dataset, data_kind, unit, end_time: number|null,
    events: [{index, time, interval}] | null,
    groups: [{index, t_start, t_end, count}] | null }

GET /datasets/{name}/recommendation
  { dataset, scope, n_used, trend: TrendInfo,
    mean_test: { direction, relative_change, consistent, note },
    confidence: "high"|"medium"|"low"|"none",
    recommended: [{ model, role: "primary"|"secondary", reasons: [string] }],
    not_recommended: [{ model, reasons: [string] }],
    evidence: [{ step, title, finding, conclusion }],
    aic: [{ model, status, aic, log_lik }] }

RunDetail       += { curve: { t: number[], m: number[] } | null, curve_note: string|null }
DatasetSummary  += { source: "builtin"|"upload" }
```

MSW 的模拟数据请按上面的形状手写，并在文件头注明“模拟数据，非计算结果”。测试里不要把模拟出来的数值当作科学结论去断言。

---

## G5.1 脚手架与数据页　`feat/G5.1-web-data`

依赖：无（新增接口先用 MSW 模拟）。

### 页面

**布局**：顶部导航，包括“数据”“建模”两项，“对比”“诊断”“结论”三项显示为灰色并标“第 6 周”；底部显示 `/health` 的状态（API 或数据库不可用时给出明确提示）。

**数据集列表**（`/datasets`）：
- 表格列：名称、来源（内置 / 上传）、口径、单位、观测数、趋势类别；
- 可以按趋势类别筛选；
- 点击某一行进入详情页。

**数据集详情**（`/datasets/:name`）：
- 概况卡片：口径、单位、n、是否删失、均值、中位数、变异系数、异常值个数、零间隔位置、可被 60 整除的比例；
- 四张图：
  1. 累计失效阶梯图（横轴为时间，来自 observations）；
  2. 失效间隔散点图（横轴为失效序号）；
  3. Laplace 因子曲线：画 ±阈值两条水平线，标出 peak_k 和 peak_u；
  4. 算术平均曲线（running_mean）；
- 分组数据画每组计数的柱状图，代替间隔散点图；
- **模型推荐面板**（来自 recommendation 接口）：
  - 置信度徽标；
  - 推理链按 step 顺序展示，每步的标题、发现、结论；
  - 首选、备选、不推荐三栏，每个模型带理由；
  - AIC 辅助表，并注明“AIC 衡量拟合，不衡量预测”；
  - `scope` 为 `full_data` 时显示提示：“基于全部数据的探索性推荐；评测流程中的推荐只使用训练段”。

**上传**（列表页的按钮，打开对话框）：
- 选择文件，填写名称、口径、单位、可选的观测截止时间；
- 提交后跳转到新数据集的详情页；
- 409、413、422 的错误原样显示后端给出的原因，不要只写“上传失败”。

### 测试

| # | 内容 |
|---|---|
| W1 | 列表页渲染 MSW 提供的数据集，筛选可用 |
| W2 | 详情页：四张图的容器和推荐面板都渲染出来；`mean` 为 null 时显示“无” |
| W3 | 上传成功后跳转；422 时显示后端返回的原因文本 |
| W4 | `/health` 返回数据库不可用时，页面显示提示且不崩溃 |

### 验收条件

- [ ] W1–W4 通过；CI 的 web 任务的五步全部通过
- [ ] `web/README.md`：启动方法（先启动 API）、`gen:api`、环境变量、目录结构
- [ ] PR 中贴出列表页、sys1 详情页、tohma 详情页的截图（使用真实后端，或标明为模拟数据）

---

## G5.2 建模页　`feat/G5.2-web-modeling`

依赖：G5.1。

### 页面

**新建实验**（`/modeling`）：
- 选择数据集；从 `/models` 读取模型列表并多选，模型旁边显示模型族和能力；
- 选择评测方式：
  - 留出：填写 `n_train`、`n_test`；
  - 滚动：填写 `start`、`refit_every`；
- 可选“训练段内调参”；
- 提交 `POST /experiments`：
  - 实验是同步执行的，可能需要几十秒，要显示进行中状态，期间禁止重复提交；
  - 超时或失败时显示后端给出的原因。

**实验详情**（`/experiments/:id`）：
- 实验状态徽标，说明 `ok`、`ok_with_missing`、`partial_failure` 三种状态各自的含义；
- **参数表**：每个模型一行，列出参数（± 标准误）、ln L、AIC、状态、warnings、耗时；状态不是 OK 时整行标色并显示原因；
- **指标表**：按 `all`、`common`、`comparable` 三种口径切换，列出五项指标和 n_used；缺失值显示“无”；
- **累计失效拟合图**：观测用实线阶梯，模型曲线 `curve` 用虚线；`curve` 为 null 的模型不画，并在图下注明 `curve_note`；
- **失效间隔预测对比图**（数据来自 `/predictions`）：
  - 实测用实线，各模型的预测用虚线；
  - 图例写“模型名 RMSE=…”，RMSE 取自 API 返回的指标，不在前端计算；
  - 状态不是 ok 的预测点（如 `no_finite_median`）不画数值，在横轴上用特殊标记标出，悬停时显示状态和原因。

**实验列表**（`/experiments`）：按时间倒序列出，点击进入详情页。

### 测试

| # | 内容 |
|---|---|
| M1 | 表单校验：未选模型不能提交；留出评测的 `n_train` + `n_test` 超过 n 时给出提示（只校验输入，不做科学计算） |
| M2 | 提交过程中按钮被禁用；后端返回 422 时显示原因 |
| M3 | 详情页：非 OK 的运行整行标色并显示原因；`curve` 为 null 的模型没有画曲线，且注明原因 |
| M4 | 预测对比图中，`no_finite_median` 的点不作为数值出现在图的数据序列里 |

### 验收条件

- [ ] M1–M4 通过；CI 的 web 任务通过
- [ ] 连接真实后端，在 sys1 上跑一次留出评测（例如 GO、MO、JM、ARIMA），把详情页截图贴进 PR

---

## 本卡不要做的事

- 不做对比页、诊断页、结论卡页（第 6 周）。
- 不在前端计算任何指标、参数或统计量，不对预测值做截断或平滑。
- 不修改 `web/` 以外的目录。
