# 第 3 周任务卡（二）：GM(1,1)、H1 滚动评测、MySQL、FastAPI（交给 GPT）

> 发布：Claude（主控）　执行：GPT　批准合并：用户
> 本卡目标：补齐第 8 个模型，把评测升级为 RFC 的 H1 主榜（滚动一步预测），并为第 4 周的 Web 界面准备数据库和 API。完成后打 **v0.3.0**。
> 老师检查时能演示：
> 1. GM(1,1) 复现教材表 6.3、6.4；
> 2. 8 个模型在 sys1 上做滚动一步预测，并在“共同评分点”上排名；
> 3. 实验结果写入本机 MySQL；
> 4. 浏览器打开 `/docs` 调用 API 跑一次实验。
>
> 开工前请阅读：`AGENTS.md`、`docs/rfc/RFC-001_总体方案与路线图.md` 第 4.4、5.4 节、`docs/adr/ADR-002`、`docs/adr/ADR-003`、`docs/tasks/W3_GPT_任务卡.md`（了解 DataDrivenModel、TimeSeriesTuner 等已有接口）、`docs/research/textbook-verification.md`。如果与本卡冲突，以本卡为准，并在 PR 中指出冲突。

## 通用约定

- 第 1–3 周的约定继续有效：一张卡一个分支、一个 PR；Conventional Commits；提交和 PR 不加 AI 署名；不推送 main，不强制推送。
- 科学红线不变。本卡特别强调：
  - **红线 4**：滚动评测中，第 i 步只能使用前 i 个失效的信息；
  - **红线 5**：排名只能在所有模型都有预测的“共同评分点”上进行。
- **测试耗时**：目前全套测试已经要 4–10 分钟。本卡新增的慢测试（真实数据滚动评测、MySQL 集成）请用 `@pytest.mark.slow` 标记；在 `pyproject.toml` 中注册 `slow` 标记，CI 照常全部运行，本地可以用 `-m "not slow"` 快速检查。

---

## T3.5 GM(1,1) 灰色模型　`feat/T3.5-gm11`

依赖：无，可以最先做。

### 1. 教材口径（已由 Claude 复算确认）

教材 6.2.2（p104–106）把 GM(1,1) 用在 **NTDS 的失效时刻序列**上，每次取**最近的 m 个失效时刻**建模，预测下一个失效时刻（教材取 m = 7 和 9，并说明 m 一般取 7–14）。

| 步骤 | 公式 | 式号 |
|---|---|---|
| 一次累加（1-AGO） | x⁽¹⁾(k) = Σᵢ₌₁ᵏ x⁽⁰⁾(i) | 6.18 |
| 紧邻均值 | z⁽¹⁾(k) = ½[x⁽¹⁾(k) + x⁽¹⁾(k−1)]，k = 2…n | 6.19 |
| 白化方程 | dx⁽¹⁾/dt + a x⁽¹⁾ = b | 6.17 |
| 最小二乘 | [a, b]ᵀ = (BᵀB)⁻¹BᵀY，B = [−z⁽¹⁾(k), 1]，Y = [x⁽⁰⁾(2)…x⁽⁰⁾(n)]ᵀ | 6.20–6.21 |
| 时间响应 | x̂⁽¹⁾(k+1) = (x⁽⁰⁾(1) − b/a)e^(−ak) + b/a | 6.22 |
| 累减还原 | x̂⁽⁰⁾(k+1) = x̂⁽¹⁾(k+1) − x̂⁽¹⁾(k) | 6.23–6.24 |
| 平均相对误差 | α = (1/n) Σₖ₌₁ⁿ \|x⁽⁰⁾(k) − x̂⁽⁰⁾(k)\| / x⁽⁰⁾(k)；**k 从 1 开始**，k = 1 时残差恒为 0，但仍计入 n | 6.27 |

**教材表 6.4 的“间隔”口径不一致（勘误 E6，本卡附带写入核对报告）**：
- 第 27 个间隔用的是 t̂₂₇ − t₂₆（预测时刻减**实测**时刻）；
- 第 28–31 个用的是 t̂ᵢ − t̂ᵢ₋₁（两次**预测**时刻相减）。

正确的下一间隔预测应统一为 t̂ᵢ − tᵢ₋₁（实测）。系统中，教材复现按教材口径做，正式评测一律用正确口径。

### 2. 要做什么

**(1) `models/gm11.py`**：`GM11(DataDrivenModel)`，family = `"timeseries"`。
- 参数：m（窗口内失效时刻个数，默认 7），要求 4 ≤ m；
- `_train`：把训练段间隔累加为失效时刻，取最后 m 个建模。在 `params` 中记录：
  - a（发展系数为 −a）、b（灰作用量）、α（式 6.27）；
  - 精度等级（按 α 分级：≤0.01 一级、≤0.05 二级、≤0.10 三级、≤0.20 四级，否则不合格）；
  - 后验差比 C = S₂/S₁ 和小误差概率 P = P(\|εₖ − ε̄\| < 0.6745 S₁)（灰色系统理论的标准检验，见刘思峰等《灰色系统理论及其应用》），**只作为诊断，不改变状态**；
- `_one_step(series)`：把 history 的间隔累加为时刻，**用最近 m 个实测时刻重新建模**（灰色系统的“等维新息”做法，每次只用过去的数据，不泄漏），预测下一时刻 t̂，返回 t̂ − t_last。basis = `regression_point`；
- `predict(steps)`：把预测时刻追加到序列中递推，basis = `recursive_point`；
- 失败：
  - history 少于 m 个时刻时，`_one_step` 抛 `InsufficientHistory`；
  - \|a\| < 1e-12（白化方程退化）、BᵀB 奇异时返回 `FAILED`；
  - **不加任何正则项**。教材 P68 提到可以“加正则项”，但这会改变最小二乘解，与红线 1 冲突；奇异就如实报告。

**(2) 教材复现**：在 `validation/textbook.py` 中增加 `replicate_table_6_3_6_4_gm(m)`，返回 5 个 α、ᾱ、精度等级、按教材口径的 5 个间隔，以及按正确口径的 5 个间隔。结果带 `convention="textbook_mixed"` 和说明文字。

**(3) 命令行**：注册 `gm11`；`rlab board textbook` 增加 GM 两列（m = 7、9）的复现输出。

**(4) 规格说明**：`docs/model-spec/GM11.md`，写出全部公式、口径差异说明、C 和 P 的定义、伪代码和参考文献。

### 3. 黄金测试（参考值由 Claude 复算，与教材 4 位小数全部一致）

| # | 内容 | 期望值 | 容差 | 来源 |
|---|---|---|---|---|
| G7 | m = 7，教材口径的间隔（第 27–31 个） | 67.569140、61.180073、63.029223、14.200139、20.602674 | 绝对 1e-4 | 表 6.4，p106 |
| G8 | m = 9，教材口径的间隔 | 67.132947、69.624421、63.030928、28.706099、10.699666 | 绝对 1e-4 | 表 6.4 |
| G9 | m = 7 的 α₁…α₅ 和 ᾱ | 0.084449、0.074270、0.071190、0.054299、0.057597；ᾱ = 0.068361；三级 | 绝对 1e-5 | 表 6.3，p106 |
| G10 | m = 9 的 α₁…α₅ 和 ᾱ | 0.080307、0.066170、0.064765、0.078144、0.083209；ᾱ = 0.074519；三级 | 绝对 1e-5 | 表 6.3 |
| G11 | 第一个窗口（t₂₀…t₂₆，m = 7）的参数 | a = −0.14804643，b = 105.659804，t̂₂₇ = 317.569140 | 相对 1e-6 | Claude 复算 |
| G12 | 正确口径，m = 7 | 67.5691、41.7492、57.7784、59.9786、71.5812 | 绝对 1e-3 | Claude 复算 |

另加单元测试：序列 [2.874, 3.278, 3.337, 3.390, 3.679] 的 a = −0.0372044、b = 3.0653633（常见教学算例，用来检验最小二乘的实现，出处待核实，所以不作为黄金测试）；以及等差序列等使 BᵀB 奇异或 a = 0 的情形返回 `FAILED`。

### 验收条件

- [ ] G7–G12 和单元测试通过
- [ ] `rlab board textbook` 输出 GM 两列，与教材值并列，并注明口径
- [ ] `docs/research/textbook-verification.md` 增加勘误 E6 和“表 6.3 已完全复现”
- [ ] 第 8 个模型注册到 `rlab board course` 中

---

## T3.6 H1 滚动一步预测与实验编排　`feat/T3.6-rolling`

依赖：无（GM11 合并后会自动出现在评测中）。

### 背景

目前的留出评测有两个问题：
1. 每个模型只拟合一次，测试段越长，参数越过时；
2. 各模型的 n_used 不同（例如 sys1 上 JM 只有 6 个点），无法公平排名。

RFC 的 H1 主榜正是为此设计的。

### 要做什么

**(1) `validation/rolling.py`**

```python
@dataclass(frozen=True)
class RollingSpec:
    start: int | None = None     # 第一个预测起点 n₀；默认 max(⌈n/2⌉, 20)
    refit_every: int = 1         # 每隔几步重新拟合；1 = 每步重拟合（RFC 定义）
    end: int | None = None       # 最后一个被预测的失效序号；默认 n

def run_rolling(model_factory, data: EventData, spec, config) -> RollingResult: ...
```

- 对 i = n₀, n₀+1, …, n−1：
  - 用**前 i 个失效**构造 EventData（end_time = tᵢ，不带任何未来信息）；
  - 需要时重新拟合（`(i − n₀) % refit_every == 0`）；
  - 调用 `predict_next(前 i 个失效)`，与实测的第 i+1 个间隔比较；
- 每一步记录：i、实测值、forecast（含 status、basis、point、reason）、本步是否重拟合、拟合状态；
- 拟合失败只影响这一步（记为缺失预测），**不中断整个滚动过程**，也不影响其他模型；
- 删失数据：滚动只在失效之间进行，最后一次失效之后的删失尾段不作为预测目标。

**(2) 超参数与定阶只在初始段上确定一次**

- BP、SVR：用 `TimeSeriesTuner` 在前 n₀ 个失效的间隔上寻优一次，之后固定超参数，只重新训练权值；
- ARIMA：在前 n₀ 个上定阶一次，之后每步只重新估计系数。为此给 `ARIMA` 增加 `order: tuple[int, int, int] | None` 参数，给定时跳过定阶；
- 在结果中记录“定阶 / 寻优所用的段”，证明测试点没有参与。

**(3) 共同评分点**

`compare_rolling(results) -> CommonBoard`：
- 每个模型各自的指标（全部有预测的点）；
- **共同评分点**上的指标：所有模型都给出 OK 预测的失效序号的交集。**排名只在这里进行**；
- 共同点数少于 10 时，在输出中注明“共同评分点不足，排名不可靠”。

**(4) 实验编排：`reliabilitylab/experiment.py`**（展示层 / 编排层，RFC 5.3）

```python
@dataclass(frozen=True)
class ExperimentSpec:
    dataset: str
    models: tuple[str, ...]
    mode: Literal["holdout", "rolling"]
    n_train: int | None = None   # holdout 用
    n_test: int | None = None
    rolling: RollingSpec | None = None
    tune: bool = False
    seed: int = 0

def run_experiment(spec) -> ExperimentResult: ...
```

- 一个模型失败不影响其他模型（课件 P63）；
- `ExperimentResult` 中包含 spec、git commit（`git rev-parse HEAD`，取不到时为 None）、开始与结束时间、每个模型的拟合结果、逐点预测和指标。**这是第 3–4 周数据库和 API 的唯一数据来源**；
- `rlab board course` 改为调用 `run_experiment`，输出不变。

**(5) 命令行与图**

- `rlab board rolling <数据> [--start N] [--refit-every K] [--models ...] [--tune] [--out DIR]`：输出逐点预测 CSV、各模型指标、共同评分点指标与排名；
- 图（`viz/model_plots.py`）：
  - 滚动一步预测对比图：实测间隔与各模型预测，横轴为失效序号；
  - 累计绝对误差曲线：横轴为失效序号，纵轴为到该点为止的绝对误差累计，用来看“哪个模型后来居上”。

### 测试

| # | 内容 |
|---|---|
| R1 | 泄漏检查：用一个记录“见到的最大失效序号”的间谍模型，断言第 i 步拟合和预测时见到的最大序号都是 i |
| R2 | refit_every = 3 时，拟合次数为 ⌈(n − n₀)/3⌉ |
| R3 | 某一步拟合失败时，只有这一步缺失，其余步正常 |
| R4 | 共同评分点等于各模型 OK 点的交集；共同点少于 10 时给出提示 |
| R5 | NTDS（n₀ = 20）上 JM、GO、MO 能运行；JM 第 21 个点的预测等于“前 20 点拟合后的条件中位数”，与单独调用 `fit` + `predict_next` 的结果一致 |
| R6（slow） | sys1，n₀ = 68，8 个模型，refit_every = 1，`--tune`，能在 10 分钟内跑完 |
| R7 | ARIMA 给定 order 时不再定阶，参数个数与 order 一致 |
| R8 | `run_experiment` 中一个模型抛异常时，其余模型结果完整，失败模型的状态为 FAILED |

### 验收条件

- [ ] R1–R8 通过
- [ ] **把 sys1 上 8 个模型的滚动评测表（各自指标 + 共同评分点指标与排名）贴在 PR 描述里**，Claude 会据此撰写 H1 的分析
- [ ] `docs/model-spec/README.md` 增加“评测协议”一节，写清 H1 的定义、初始段的用途和共同评分点规则

---

## T3.7 MySQL 数据库与迁移　`feat/T3.7-mysql`

依赖：T3.6 合并后开始（表结构要对应 `ExperimentResult`）。

### 要做什么

**(1) 新建 `api/` 包**（与 `core/` 平级，ADR-001）

- `api/pyproject.toml`：依赖 `reliabilitylab`（本地路径）、`sqlalchemy>=2.0`、`alembic>=1.13`、`pymysql>=1.1`、`pydantic-settings>=2`、`cryptography`（MySQL 8 默认认证需要）；dev 依赖 `pytest`、`httpx`；
- **核心库不得导入 `api`**。在 `core/pyproject.toml` 的 import-linter 中增加一条 forbidden 契约，禁止 `reliabilitylab` 导入 `reliabilitylab_api`。

**(2) 配置**（ADR-002）

- `DATABASE_URL` 从 `.env` 读取，例如 `mysql+pymysql://rlab:***@127.0.0.1:3306/reliabilitylab?charset=utf8mb4`；
- 提交 `.env.example`，**不提交 `.env`**；
- 单元测试使用 SQLite 内存库。

**(3) 表结构（SQLAlchemy 2.0 声明式，RFC 5.4）**

| 表 | 主要字段 | 说明 |
|---|---|---|
| `datasets` | id、name（唯一）、data_kind、unit、n_failures、censor_time、source、license、sha256、notes、imported_at | 数据集元数据 |
| `observations` | dataset_id、idx、t_start、t_end、value、count | 长表；事件数据填 value（间隔），分组数据填 count；(dataset_id, idx) 唯一 |
| `experiments` | id、dataset_id、mode、spec_json、seed、git_commit、started_at、finished_at、status | 一次实验 |
| `model_runs` | id、experiment_id、model、status、params_json、std_err_json、log_lik、aic、warnings_json、elapsed_s、tuning_json | 一个模型在一次实验中的结果 |
| `predictions` | run_id、idx、actual、point、median、mean、status、basis、reason、refitted | 逐点预测；(run_id, idx) 唯一 |
| `metrics` | run_id、scope（`all` / `common`）、name、value、n_used | 指标 |

- 字符集 `utf8mb4`；JSON 字段用 MySQL 的 JSON 类型（SQLite 中自动降级为 TEXT）；
- 浮点字段用 DOUBLE；**NaN、inf 不得写成 0**，存为 NULL，并保留对应的 status 和 reason。

**(4) Alembic**：初始迁移 `0001_initial`，`alembic upgrade head` 在 SQLite 和 MySQL 上都能运行。

**(5) 读写函数**：`api/reliabilitylab_api/repository.py`
- `import_datasets(session)`：从注册表导入全部数据集，可重复运行；以 sha256 判断是否变化；
- `save_experiment(session, result: ExperimentResult) -> int`；
- `load_experiment(session, id)`。

### 测试

| # | 内容 |
|---|---|
| D1 | SQLite 上 `alembic upgrade head` 后表结构完整，`downgrade base` 能回滚 |
| D2 | `import_datasets` 运行两次，行数不变（幂等）；sys1 的 observations 有 136 行 |
| D3 | 保存一次 NTDS 留出实验后读回，指标与原始结果逐项相等；NaN 存为 NULL 后读回仍为 NaN，status 保留 |
| D4（slow，需环境变量 `RLAB_MYSQL_URL`，否则跳过） | 在本机 MySQL 上完成 D1–D3 |
| D5 | CI 中新增 `api` 任务：用 GitHub Actions 的 `mysql:8.0` 服务容器，运行迁移和 D1–D3。`.github/workflows/ci.yml` 属于 Claude 的目录，本卡授权修改，请在 PR 中说明改动 |

### 验收条件

- [ ] D1–D5 通过
- [ ] README 增加“本机 MySQL 初始化”一节：建库、建用户 `rlab`、授权、配置 `.env`、执行迁移和导入数据集的命令
- [ ] `docs/adr/ADR-005-数据库表结构.md`：写出表结构与 RFC 5.4 的差异及理由（由 GPT 起草，Claude 审查）

---

## T3.8 FastAPI 骨架　`feat/T3.8-fastapi`

依赖：T3.7 合并后开始。

### 要做什么

`api/reliabilitylab_api/main.py`，同步执行（实验规模小，第 4 周再考虑后台任务）。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 服务与数据库状态 |
| GET | `/datasets` | 数据集列表（名称、口径、失效数、单位、趋势类别） |
| GET | `/datasets/{name}` | 元数据、EDA 摘要、Laplace 序列与趋势判定理由 |
| GET | `/models` | 模型注册表：名称、类别（经典 / 智能 / 时序）、ModelCard |
| POST | `/experiments` | 请求体为 `ExperimentSpec`，调用 `run_experiment`，写入数据库，返回实验 id 和摘要 |
| GET | `/experiments` | 最近的实验列表 |
| GET | `/experiments/{id}` | 实验详情：每个模型的状态、参数和指标（含共同评分点） |
| GET | `/experiments/{id}/predictions` | 逐点预测，可按 model 过滤 |

- 请求和响应都用 Pydantic 模型；NaN 和 inf 序列化为 `null`，并保留 status；
- 参数非法（未知数据集、未知模型、窗口越界）返回 422，并给出中文说明；
- 跨域：允许 `http://localhost:5173`（第 4 周 Vite 前端的默认端口）；
- **接口契约**：把 `app.openapi()` 导出到 `docs/api/openapi.yaml` 并提交；加一个测试，断言提交的文件与当前代码生成的完全一致，防止接口悄悄变化（AGENTS.md：接口变更先改 openapi.yaml）；
- 启动命令：`uvicorn reliabilitylab_api.main:app --reload`，写入 README。

### 测试

| # | 内容 |
|---|---|
| F1 | 用 `httpx` / `TestClient` 和 SQLite 测试全部端点的正常路径 |
| F2 | 未知数据集、未知模型、`n_train + n_test > n` 时返回 422 |
| F3 | POST 一次 NTDS 实验后 GET 详情，指标与直接调用 `run_experiment` 的结果一致 |
| F4 | `docs/api/openapi.yaml` 与代码生成的一致 |
| F5 | 含 NO_FINITE_MEDIAN 预测的实验，JSON 中 point 为 null、status 为 `no_finite_median` |

### 验收条件

- [ ] F1–F5 通过
- [ ] 在本机启动后，浏览器打开 `http://127.0.0.1:8000/docs` 能调用 POST /experiments 跑通 NTDS 和 sys1 实验。**请在 PR 中附一张截图**

---

## 完成后

T3.5–T3.8 全部合并、CI 通过后，由用户决定是否打 **v0.3.0**。

## 本卡不要做的事

- 不做前端（第 4 周，Gemini 负责）。
- 不做组合模型（第 4 周）、模型推荐（第 5 周）、u-plot / PLR（第 5 周）、可靠性结论卡（第 6 周）。
- 不要为了让 GM(1,1) 不奇异而加正则项，也不要为了让滚动评测更快而改用测试点调参。
