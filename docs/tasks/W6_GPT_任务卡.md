# 第 6 周任务卡：可靠性结论卡（H4）与 Web 对比、诊断、结论接口（交给 GPT）

> 发布：Claude（主控）　执行：GPT　批准合并：用户
> 本周目标：**v0.6.0**（RFC 第 6 节 W6）。老师检查时能演示“还需要再测多久”：对选定的经典模型，给出以下结论，**全部附带置信区间**：
> - 剩余错误数；
> - 当前失效强度；
> - 任务可靠度 R(Δ|t)；
> - 达到目标可靠度或目标强度还需的测试时间。
>
> 开工前请阅读：`AGENTS.md`、RFC-001 第 1 节（开篇三问）、第 2 节 H4、第 4.2 节（能力表）、`docs/model-spec/` 下的 GO、JM、MO、ISS，以及 `validation/profile.py`（T5.3）。与本卡冲突时以本卡为准，并在 PR 中指出。

## 通用约定

- 前几周的约定继续有效：一张卡一个分支、一个 PR；Conventional Commits；提交和 PR 不加 AI 署名；不推送 main，不强制推送；慢测试用 `@pytest.mark.slow`；随机过程固定种子，种子写入结果。
- **红线 2 在本周的含义**：
  - 拟合状态不是 OK 的模型不出结论卡，并写明原因；
  - 某个量不存在时（例如 MO 没有有限的剩余错误数），写“不适用”及原因，不给数值；
  - 置信区间某一端不存在时为 None 并附原因，**不得**用搜索边界或 bootstrap 的极端值代替；
  - bootstrap 中拟合失败的样本**计数并报告**，不得静默丢弃后假装 B 个样本都有效。
- **结论卡用的是全部观测数据**（发布决策看的是“到现在为止”的全部证据），与留出评测、滚动评测无关，也不参与任何评测排名。

---

## T6.1 结论卡核心：协方差、delta 方法与参数 bootstrap　`feat/T6.1-conclusion`

依赖：无。

### 1. 协方差矩阵（`models/base.py`）

`FitResult` 目前只保存标准误，delta 方法需要完整的协方差矩阵。

- 新增字段 `covariance: tuple[tuple[float, ...], ...] | None`，行列顺序与 `params` 的键顺序一致。
- 在 `_finalize` 中用已有的 Hessian 计算：Cov_z = H⁻¹。
  - log 变换时要换回原参数空间：Cov_θ = diag(θ) · Cov_z · diag(θ)；
  - 标准误继续取 Cov_θ 对角线的平方根，**数值必须与现在完全一致**（加一个回归测试）。
- 拟合状态不是 OK，或 Hessian 不正定时，为 None，原因写进 warnings（沿用现有逻辑）。

### 2. 结论量（`decision/conclusion.py`）

观测截止时刻记为 T（`EventData.end_time`），已观测失效数记为 n。只支持事件数据上的 JM、GO、MO、ISS（能力表）；其他模型调用时抛出 `ValueError` 并说明原因。

| 键 | 含义 | GO / ISS（有界 NHPP） | MO（无界 NHPP） | JM |
|---|---|---|---|---|
| `remaining_failures` | 剩余错误数（期望） | a − m(T) | **不适用**：m(∞) = ∞ | N₀ − n |
| `current_intensity` | 当前失效强度 | λ(T) | λ(T) | φ(N₀ − n) |
| `mission_reliability` | 任务可靠度 R(Δ\|T) | exp{−[m(T+Δ) − m(T)]} | 同左 | exp{−φ(N₀ − n)Δ} |
| `time_to_target_reliability` | 再测多久使 R(Δ\|T+τ) ≥ R* | 解 m(T+τ+Δ) − m(T+τ) = −ln R*，取 τ ≥ 0 的最小解 | 同左 | 见下 |
| `time_to_target_intensity` | 再测多久使强度 ≤ λ* | 解 λ(T+τ) = λ* | 同左 | 见下 |

- **已经达标**（τ 的解 ≤ 0）时，τ = 0，并注明“已达标”。
- **永远达不到**时（例如 ISS 处于强度上升段，或目标高于该模型可能达到的值），value 为 None，并说明原因。
- **GO 有闭式解**：τ = (1/b)·ln[a(1 − e^(−bΔ)) / (−ln R*)] − T，以及 τ = (1/b)·ln(ab/λ*) − T。其余模型用一维求根，括号区间先对数扩张，找不到根时按“达不到”处理，**不要**用扩张上限作为解。
- **JM 只在失效时刻改变强度**：令 k 为满足 exp{−φ(N₀ − n − k)Δ} ≥ R* 的最小非负整数（强度同理），再测时间取期望 Σⱼ₌₀^(k−1) 1/[φ(N₀ − n − j)]。如果 N₀ − n − k < 0，表示要排除的错误比估计的还多，按“达不到”处理。docstring 中写明：这是期望时间，k 为整数，而 N₀ 是连续估计。

### 3. 置信区间

每个量给两种 95% 区间，并列显示：

**(a) delta 方法**（RFC：Fisher 信息加 delta 方法）
- 在原参数空间对量 g(θ) 做数值梯度（中心差分，步长与参数尺度相称），Var(g) = ∇gᵀ Cov_θ ∇g。
- 为了保证区间落在合法范围内，先变换再变回：正量（剩余错误数、强度、τ > 0）在 log 尺度上计算，可靠度在 logit 尺度上计算。τ = 0（已达标）时，delta 区间为 None，并注明“点估计在边界上”。
- 协方差为 None 时，delta 区间为 None，并附原因。

**(b) 参数 bootstrap**（交叉验证）
- 按**与原数据相同的观测方式**模拟 B 组数据，默认 B = 200，上限 1000，种子固定：
  - **时间截尾**（end_time > tₙ）：NHPP 的失效数 N ~ Poisson(m(T))，失效时刻为 [0, T] 上密度 λ(t)/m(T) 的 N 个独立样本，再排序；JM 依次抽取 Exp(φ(N₀ − i + 1)) 的间隔，直到累计时间超过 T，或已无剩余错误；
  - **失效截尾**（end_time = tₙ）：模拟恰好 n 个失效。NHPP 用时间变换 m(tᵢ) = m(tᵢ₋₁) + Exp(1)；有界模型如果在 n 个之前就耗尽（m 超过 a），这一组记为失败。
- 对每组重新拟合同一个模型，计算同一个量，取 2.5% 与 97.5% 分位数作为区间。
- **拟合失败的组**（状态不是 OK，或者量为 None）要计数，并报告 `failed / B`。失败比例超过 20% 时，标记“bootstrap 区间不可靠”，但仍然给出有效组的分位数。
- 记录用时；GO、JM 在 sys1 上 B = 200 应在 30 秒内完成。

### 4. 输出与接入

```python
@dataclass(frozen=True)
class Quantity:
    key: str; label: str; unit: str
    value: float | None
    delta: tuple[float | None, float | None] | None
    bootstrap: tuple[float | None, float | None] | None
    note: str

@dataclass(frozen=True)
class ConclusionCard:
    dataset: str; model: str; status: str
    n: int; end_time: float; censored: bool
    mission: float; target_reliability: float | None; target_intensity: float | None
    quantities: tuple[Quantity, ...]
    bootstrap_b: int; bootstrap_failed: int; seed: int
    assumptions: tuple[str, ...]   # 例如“NHPP 假设失效独立”“排错即时且完美”
    warnings: tuple[str, ...]
```

- `rlab conclude <数据集> --model go|mo|jm|iss --mission Δ [--target-reliability 0.9] [--target-intensity λ*] [--bootstrap 200] [--seed 0] [--out DIR]`
- **报告**（`rlab run`）在可复现信息之前新增一节“可靠性结论卡（H4）”：
  - 对 H2 推荐的首选经典模型中拟合 OK 的，各出一张卡；
  - 默认任务时长 Δ 取数据的中位间隔，目标可靠度默认 0.9；两个默认值写在节首；
  - 卡下注明“结论卡基于全部观测数据，不参与评测排名”。

### 测试

| # | 内容 |
|---|---|
| C1 | NTDS 前 26 个间隔：GO 的 `remaining_failures` = a − 26，与 GO 黄金值 a = 33.99 一致（≈ 7.99）；JM 的 `remaining_failures` = N₀ − 26（≈ 5.22）。PR 中顺带说明：NTDS 实际又发现了 8 个错误（第 27–34 个），但它们分属不同的测试阶段，不能直接拿来“验证”这个数 |
| C2 | 闭式解与数值解一致：GO 的两个 τ，用通用求根路径算出的结果与闭式解的相对误差 < 1e-8 |
| C3 | 已达标：把 R* 设得很低，τ = 0，并注明“已达标”，delta 区间为 None；达不到：MO 的剩余错误数为“不适用”；JM 中 k 超出剩余错误数时 value 为 None |
| C4 | 协方差：标准误与改动前完全相同；log 变换下 Cov_θ 的对角线等于 std_err² |
| C5 | delta 方法：GO 的 λ(T) 梯度用解析梯度核对（∂λ/∂a = b·e^(−bT)，∂λ/∂b = a·e^(−bT)·(1 − bT)） |
| C6（slow） | 覆盖率模拟：以已知的 GO 参数（a = 100，b = 0.02，T = 200，时间截尾）模拟 300 组数据，剩余错误数的 delta 区间覆盖率在 [0.88, 0.99] 内；bootstrap 用较小的 B 抽查 30 组。把覆盖率写进 PR |
| C7（slow） | sys1 与 NTDS 的 GO、JM 结论卡（Δ = 中位间隔，R* = 0.9）贴进 PR，与 T5.3 的剖面区间对照，说明两者是否一致 |

### 验收条件

- [ ] C1–C7 通过；`rlab conclude` 可用；报告新增结论卡一节
- [ ] `docs/model-spec/CONCLUSION.md`：各量的公式、达标与达不到的判定、delta 方法的变换、bootstrap 的观测方式与失败计数规则、局限（模型假设成立时才有意义）

---

## T6.2 Web 所需接口：对比、诊断、剖面、结论卡　`feat/T6.2-api-pages`

依赖：T6.1（结论卡接口）。**接口先行**：第一个提交只改 `docs/api/openapi.yaml`，开 Draft PR 给 Claude 审查，通过后再实现。Gemini 会按本节的约定先用模拟数据开发。

### 1. 持久化预测分布（滚动实验）

- `predictions` 表增加可为空的 `u` 与 `logpdf` 两列（Alembic 迁移）；
- `POST /experiments` 在 rolling 模式下，对有预测分布的模型自动记录这两列（`record_prequential=True`）；
- 迁移之前创建的实验没有这两列的数据，诊断接口对它们返回 409，`code = prequential_unavailable`，提示用户重新运行。

### 2. 新增接口

| 方法与路径 | 说明 |
|---|---|
| `GET /experiments/{id}/comparison` | 对比页：三种口径（all / common / comparable）的名次和指标、共同点上的累计绝对误差曲线、覆盖不足的模型、残差检验 |
| `GET /experiments/{id}/prequential?reference=GO` | 诊断页：u-plot、y-plot、PLR（只用于 rolling 实验；holdout 实验返回 422，`code = not_rolling`） |
| `GET /datasets/{name}/profile?model=go\|jm` | 诊断页：剖面似然与 GO 曲面（复用 T5.3） |
| `GET /datasets/{name}/conclusion?model=…&mission=…&target_reliability=…&target_intensity=…&bootstrap=200&seed=0` | 结论卡页（复用 T6.1）；B > 1000 时返回 422 |

所有数值都由后端算出，前端只负责展示，**包括累计绝对误差和排名**。错误响应沿用 T5.4 的 `ErrorResponse`。

### 3. Schema（字段名即约定，类型以 openapi.yaml 为准）

```text
Comparison {
  experiment_id, mode,
  scopes: { all|common|comparable: {
      indices: [int],
      models: [{ model, rank: int|null, n_used, metrics: { mae, ae, mspe, rmse, r2: number|null } }],
      cumulative_abs_error: [{ model, values: [number|null] }]   // 与 indices 一一对应；holdout 实验为 []
  } },
  excluded: [{ model, coverage, reason }],
  residual_tests: [{ model, n, mean, std, skewness, ljung_box_p, ljung_box_lag, runs_z, note }]
}

Prequential {
  experiment_id, common_steps: int,
  models: [{ model, n, log_likelihood: number|null, log_lik_steps: int,
             u_plot: { n, d, p_value, direction, points: [[u, F]] } | null,
             y_plot: { n, d, p_value, points: [[i/m, y]] } | null,
             note: string|null }],
  plr: { reference, curves: [{ model, steps: [int], values: [number] }] },
  plr_matrix: [{ first, second, final }]
}

Profile {
  dataset, model, n,
  parameters: [{ parameter, mle: number|null, threshold,
                 interval: { lower: number|null, upper: number|null, note },
                 wald: { lower: number|null, upper: number|null },
                 curve: { values: [number], loglik: [number] }, notes: [string] }],
  surface: { a_values, b_values, delta: [[number]], ridge: [[b, a]], mle: [a, b] | null } | null,
  surface_note: string|null
}

Conclusion {
  dataset, model, status, n, end_time, censored,
  mission, target_reliability: number|null, target_intensity: number|null,
  quantities: [{ key, label, unit, value: number|null,
                 delta: { lower: number|null, upper: number|null } | null,
                 bootstrap: { lower: number|null, upper: number|null } | null, note }],
  bootstrap: { b, failed, seed, reliable: boolean, elapsed_s },
  assumptions: [string], warnings: [string]
}
```

### 测试

| # | 内容 |
|---|---|
| P1 | rolling 实验写入 u 与 logpdf；对同一个实验，`prequential` 返回的 D、方向、PLR 终值与 `rlab diagnose` 一致 |
| P2 | holdout 实验调用 `prequential` 返回 422 `not_rolling`；迁移前的旧实验返回 409 `prequential_unavailable` |
| P3 | `comparison` 的名次和累计绝对误差与 `compare_rolling` 一致；`indices` 与 `values` 长度相同 |
| P4 | `profile` 与 `go_profile`、`jm_profile` 一致；HPP 数据时 `mle` 为 null，`surface` 为 null 且附 `surface_note` |
| P5 | `conclusion`：NTDS 的 GO 卡与 `rlab conclude` 一致；对 BP 调用返回 422；B = 2000 返回 422 |
| P6 | openapi 契约测试通过；MySQL 8 的 CI 通过 |

### 验收条件

- [ ] P1–P6 通过；`openapi.yaml` 经 Claude 审查，最终由生成器导出，且与审查过的草案只差生成器造成的差异
- [ ] README 的 API 一节补充四个新接口

---

## 完成后

T6.1、T6.2 加上 Gemini 的 G6.1、G6.2 全部合并后，由用户决定是否打 **v0.6.0**。

## 本卡不要做的事

- 不做前端（`web/` 归 Gemini）。
- 不在结论卡里使用测试段，或任何评测结果去挑选模型。
- 不对达不到的目标给出“很大的数”，不对不存在的区间端点给出边界值。
