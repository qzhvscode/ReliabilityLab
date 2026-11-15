# 第 5 周任务卡：模型推荐、预测质量诊断、似然曲面与 Web 接口（交给 GPT）

> 发布：Claude（主控）　执行：GPT　批准合并：用户
> 本周目标：**v0.5.0**（RFC 第 6 节 W5）。老师检查时能演示：
> - **H2 有依据的模型推荐**：sys1 与 tohma 得到不同的推荐，并写出推理过程；
> - **H3 预测质量诊断**：u-plot、y-plot、序贯似然比（PLR）；
> - GO / JM 的似然曲面与剖面似然；
> - Web 端可以导入数据并运行模型（前端由 Gemini 做，本卡负责接口）。
>
> 开工前请阅读：`AGENTS.md`、RFC-001 第 2 节（H2、H3）、第 4.2–4.4 节、`docs/research/dataset-selection.md`（各数据集的趋势判定）、`docs/model-spec/GO.md` 与 `JM.md` 的剖面似然部分。与本卡冲突时以本卡为准，并在 PR 中指出。

## 通用约定

- 前几周的约定继续有效：一张卡一个分支、一个 PR；Conventional Commits；提交和 PR 不加 AI 署名；不推送 main，不强制推送；慢测试用 `@pytest.mark.slow`。
- **红线 4 在本周的含义**：
  - 模型推荐在评测流程中**只能使用训练段**，测试段不得影响推荐结果；
  - 报告里“推荐 vs 实际表现”的对照只能作为事后检查，并明确标注“不参与选择”。
- **报告节号**：T5.1 先把 `report/html.py` 的节号改成按顺序自动生成，后面两张卡插入新节时不需要手工改号。三张卡都要改报告，**合并顺序为 T5.1 → T5.2 → T5.3**，后合并的卡先 rebase 或合入 main 再开审。
- 性能预算：`rlab run --dataset sys1 --tune` 仍须在 3 分钟内完成。
- 本周的科学结论（推荐结果、诊断结论）都要如实写；如果与文献或预期不一致，照实报告并说明可能原因，不要调参去“对上”。

---

## T5.1 H2 有依据的模型推荐　`feat/T5.1-recommend`

依赖：无。

### 背景

`data/trend.py` 的 `classify_trend` 已经给出 Laplace 趋势判定和推荐模型族，但还只是一个标签。H2 要把它扩展成一条**可以解释的推理链**：趋势证据 → 数据条件 → 模型假设 → 拟合状态，最后给出首选、备选和不推荐的模型，每一项都附理由。课件 P67 的评分点是“模型选择是否有依据”。

### 要做什么

`validation/recommend.py`（需要拟合模型，所以放在验证层，不放在数据层）：

```python
def recommend(data: EventData | GroupedData, *, config: FitConfig, scope: str) -> Recommendation
```

推理分 4 步，每一步都写入 `evidence`（标题、发现、结论）：

| 步 | 内容 | 规则 |
|---|---|---|
| 1 趋势 | Laplace 判定（复用 `classify_trend`） | 原样引用类别、峰值、峰后检验值和阈值 |
| 2 印证 | 算术平均检验 τ(k) = (1/k)Σxᵢ | 相对变化 r = [τ(n) − τ(⌊n/2⌋)] / τ(⌊n/2⌋)：r > 0.1 记为上升，r < −0.1 记为下降，否则记为平稳；分母为 0 时记为“未定义”。**间隔数据**上升表示可靠性增长；**分组计数**下降表示增长。在文档中写明这是描述性判断，不是检验 |
| 3 数据条件 | 数据形态、样本量 | 分组数据只能用 GO、ISS（能力声明）；间隔数 < 50 时 BP 不推荐（理由：样本少，课件 P39 指出样本少时优先 SVR）；有删失时注明 |
| 4 拟合检查 | 在同一数据上拟合候选的经典模型 | 首选模型的拟合状态不是 OK 时降为备选并写明状态（ISS 的 β→0 边界写成“退化为 GO”）；同类似然模型之间给出 AIC 排序，作为辅助证据，并注明 AIC 衡量的是拟合优度，不是预测能力 |

趋势类别到模型的映射：

| 趋势 | 首选 | 备选 | 不推荐 |
|---|---|---|---|
| 增长 | GO、MO、JM | ISS（参数多，可作对照）、ARIMA、GM11、SVR、BP（满足样本量时） | — |
| S 型 | ISS | GO（作对照）、数据驱动模型 | JM、MO（失效强度单调递减的假设与 S 型不符） |
| 稳定 | ARIMA、GM11（注明 HPP 未实现） | SVR、BP | JM、GO、MO、ISS（没有显著增长，增长模型的假设不成立） |
| 退化 | ARIMA | GM11、SVR、BP | 全部可靠性增长模型（可靠性在退化） |
| 证据不足 | 无 | 全部，标为“探索性” | — |

**置信度**：
- 高：Laplace 判定显著，且第 2 步印证一致；
- 中：二者之一不一致；
- 低：判定处于临界区（末值或峰后检验值距阈值不足 0.1，例如 sys1g 的 −1.964）；
- 无：证据不足。

**输出**：`Recommendation`。字段与 T5.4 的接口一致，见 T5.4 的 `Recommendation` 定义。

**接入**：
- `rlab recommend <数据集> [--n N]`：`--n` 表示只用前 N 个观测，用来模拟训练段；
- 报告第 2 节“趋势与模型选择依据”改为展示完整的推理链。`rlab run` 中**只用留出评测的训练段**做推荐，`scope` 写 `training_segment`；
- 报告第 5 节之后加一个小表“推荐与实际表现对照（事后检查，不参与选择）”：列出首选模型在 H1 严格层的名次。

### 测试

| # | 内容 |
|---|---|
| R1 | sys1：增长，首选 GO、MO、JM；tohma：S 型，首选 ISS，且只给出 GO、ISS（分组数据）。**两组推荐不同** |
| R2 | sys1g：S 型、临界，置信度为“低”；sys3（38 个间隔）：BP 在“不推荐”中，理由提到样本量 |
| R3 | 稳定和退化各用一组合成数据（齐次泊松过程，以及间隔逐渐变短的序列，固定种子），映射与上表一致 |
| R4 | 泄漏检查：`rlab run` 中改变测试段的数值，推荐结果完全不变 |
| R5 | 首选模型拟合失败时（用 mock 构造 NOT_IDENTIFIABLE）降为备选并写明原因 |

### 验收条件

- [ ] R1–R5 通过；报告第 2 节有推理链，第 5 节之后有事后对照表
- [ ] 报告节号改为自动生成
- [ ] `docs/model-spec/RECOMMEND.md`：四步规则、映射表、置信度规则、局限性（启发式，不是统计保证）

---

## T5.2 H3 预测质量诊断：u-plot、y-plot、序贯似然比　`feat/T5.2-prequential`

依赖：无，可与 T5.1 并行（报告部分在 T5.1 合并后再接入）。

### 背景

五项指标只看点预测。Abdel-Ghaly, Chan & Littlewood (1986) 的方法看的是**预测分布**是否可信：

- **u-plot**：看预测是否系统性偏乐观或偏悲观；
- **y-plot**：看偏差是否随时间漂移；
- **PLR**：比较两个模型的预测分布谁更好。

T4.1 已经提供了 `predictive_cdf` 和 `predictive_logpdf`（JM、GO、MO、ISS、ARIMA）。

### 要做什么

**(1) 在滚动评测中记录 uᵢ**：在第 i 步记录 uᵢ = F̂ᵢ(xᵢ)，即下一间隔的预测 CDF 在实际观测值处的取值。只对提供预测分布的模型记录，开关与现有的 `record_logpdf` 同类，保持向后兼容。JM 处于 EXHAUSTED 等无法计算的情况时，记为缺失并计数。

**(2) `validation/prequential.py`**：

| 函数 | 内容 |
|---|---|
| `u_plot(us)` | 经验分布与均匀分布的 KS 距离 D 和 p 值（`scipy.stats.kstest`）；**方向**：取偏差绝对值最大处的符号 d = Fₙ(u) − u，d > 0 判为**偏乐观**（实际间隔普遍短于预测），d < 0 判为**偏悲观** |
| `y_plot(us)` | 按时间顺序取 xᵢ = −ln(1 − uᵢ)，yᵢ = Σⱼ≤ᵢ xⱼ / Σⱼ≤ₘ xⱼ（i = 1..m−1），对均匀分布做 KS 检验。uᵢ = 1 时 xᵢ 为无穷，该点排除并计数，不得截断成一个大数 |
| `plr(a, b)` | 两个模型在共同步上的 ln PLRᵢ = Σ[ln f_A(xⱼ) − ln f_B(xⱼ)]，返回整条曲线和终值。终值 > 0 表示 A 的预测分布更好；只报告数值和方向，不做显著性判断 |
| `prequential_table(results)` | 各模型在共同步上的预测对数似然总和、u-plot D 与方向、y-plot D，以及两两 PLR 终值矩阵 |

文档中说明两点：
- GO、ISS 的预测分布是亏损分布，uᵢ 不会超过 F(∞)，按原值使用；
- ARIMA 的预测分布是正态近似。

**(3) 图**（`viz/prequential_plots.py`）：
- u-plot：阶梯线加对角线，标出 D 和方向；
- y-plot：同样的形式；
- PLR 曲线：各模型对参考模型，参考模型默认取 GO，可以指定。

**(4) 接入**：
- `rlab diagnose <数据集> --start N0 [--models ...] [--ref GO] --out DIR`；
- 报告在 H1 滚动评测之后新增一节“预测质量诊断（H3）”。

**(5) 顺带补齐课件 P61 的绘图约定**（T4 复核时发现）：
- 实测用实线，预测用虚线：滚动一步预测图和累计失效拟合图都要改；
- 滚动一步预测图的图例写出各模型的 RMSE（严格层），与留出对比图一致。

### 测试

用一个可以直接给定预测分布的桩模型来构造数据（固定种子）：

| # | 内容 |
|---|---|
| Q1 | 真实分布作为预测分布（指数间隔，速率 λ；n = 300）：u-plot、y-plot 的 KS p > 0.05 |
| Q2 | 预测速率取 λ/2（预测间隔偏长）：判为**偏乐观**，p < 0.01；预测速率取 2λ：判为**偏悲观** |
| Q3 | 前半段预测速率 λ/3、后半段 3λ：y-plot 的 KS p < 0.01 |
| Q4 | PLR：真实分布对错误分布的终值 > 0；PLR(A,B) = −PLR(B,A)；PLR(A,B) 等于两者预测对数似然之差，误差 < 1e-9 |
| Q5 | uᵢ = 1 和缺失点被排除并计数，不报错 |
| Q6（slow） | sys1，n₀ = 68：JM、GO、MO、ISS、ARIMA 的 D、p、方向与 PLR 矩阵，贴进 PR。经典文献的结论是 JM 类模型常常偏乐观；结果与此一致可以作为答辩讲点，不一致就如实报告并分析 |

### 验收条件

- [ ] Q1–Q6 通过；`rlab diagnose` 可用；报告新增 H3 一节；P61 绘图约定补齐
- [ ] `docs/model-spec/PREQUENTIAL.md`：三种方法的公式、方向判定规则、亏损分布与正态近似的说明，并引用 Abdel-Ghaly 等 (1986)

---

## T5.3 似然曲面与剖面似然　`feat/T5.3-profile-likelihood`

依赖：无（报告部分在 T5.2 合并后再接入）。

### 背景

RFC 中并入 H3 的视觉亮点。GO 的 a–b 似然存在一条“山脊”（弱可辨识），小样本时 a 的置信区间很宽，甚至没有上限。JM 的 N₀ 也有同样的现象。Wald 区间（估计值 ± 1.96 × 标准误）是对称的，掩盖了这种不对称性。

### 要做什么

`validation/profile.py`：

- **GO**：已知 b 时 â(b) = n / (1 − e^(−bT)) 有闭式解（`docs/model-spec/GO.md`），剖面对数似然 ℓₚ(b) 直接计算；a 的剖面则对每个固定的 a 一维最大化 b；
- **JM**：已知 N₀ 时 φ̂(N₀) 有闭式解（`docs/model-spec/JM.md` 式 5.8），剖面 ℓₚ(N₀) 直接计算；
- **剖面置信区间**：{θ : ℓₚ(θ) ≥ ℓ_max − χ²₁(0.95)/2}，阈值 1.920729；端点用求根求出；
- **区间没有上限时**：在搜索范围内剖面始终没有降到阈值以下，返回 `upper=None`，原因写“似然山脊：上限不存在”。**不得用网格边界代替端点**；
- **二维曲面**（GO）：在 MLE 附近的 (a, b) 网格上计算 ℓ − ℓ_max，并给出 −0.5、−1.92、−3.00（二维 95% 联合区域，χ²₂(0.95)/2）三条等高线。

**图**：
- GO 等高线图：标出 MLE 点和山脊线 â(b)；
- GO 的 a、b 剖面曲线和 JM 的 N₀ 剖面曲线：画出阈值线和区间端点，没有上限时用箭头标注。

**接入**：
- `rlab profile <数据集> --model go|jm [--n N]`；
- 报告新增“似然曲面与剖面区间”一节：剖面区间与 Wald 区间对照表，加上述三张图。

### 测试

| # | 内容 |
|---|---|
| S1 | NTDS 前 26 个（勘误 E2）：ℓₚ(b̂) 等于 GO 的 lnL，a 与黄金值一致，误差 < 1e-8 |
| S2 | 区间端点处 ℓₚ = ℓ_max − 1.920729，误差 < 1e-6 |
| S3 | 构造一组 JM 没有有限内点极大值、或 N₀ 没有上限的数据（判据见 JM.md：W/S ≤ (n−1)/2）：`upper=None` 且原因正确 |
| S4 | 曲面网格上沿每个 b 取 a 方向的最大值，与 ℓₚ(b) 一致（容差与网格分辨率相称） |
| S5（slow） | NTDS 与 sys1 的剖面区间、Wald 区间对照表贴进 PR；预期 NTDS 的 a 区间明显不对称 |

### 验收条件

- [ ] S1–S5 通过；`rlab profile` 可用；报告新增一节
- [ ] `GO.md`、`JM.md` 补充剖面区间与 Wald 区间的说明

---

## T5.4 Web 所需接口　`feat/T5.4-api-web`

依赖：T5.1（推荐接口需要 `recommend`）。**接口先行**：第一个提交只改 `docs/api/openapi.yaml`，开 Draft PR 给 Claude 审查；通过后再实现。Gemini 会按本节的约定先用 Mock 开发前端。

### 接口

| 方法与路径 | 说明 |
|---|---|
| `POST /datasets` | 上传数据集（multipart）：`file`（UTF-8 CSV）、`name`、`data_kind`（`interfailure_times` / `failure_times` / `grouped_counts`）、`unit`、可选的 `end_time`。返回 201 和 `DatasetDetail` |
| `GET /datasets/{name}/observations` | 返回绘图所需的原始观测 |
| `GET /datasets/{name}/recommendation` | 在全部数据上运行 `recommend`，`scope` 为 `full_data`（探索性） |
| `GET /datasets`、`GET /datasets/{name}` | 增加 `source` 字段：`builtin` 或 `upload` |
| `GET /experiments/{id}` | `RunDetail` 增加 `curve`：有均值函数的模型返回 `{t: number[], m: number[]}`（200 个点，覆盖 [0, 1.2 × 观测截止时间]），其他模型返回 null 并在 `curve_note` 中说明 |

**上传规则**：
- 解析和校验**复用 `data/io.py` 与数据契约**，不另写一套规则；
- 首行不是数字时视为表头；`grouped_counts` 为一列计数，各组时长相等，按 1 个单位处理，在文档中写明；
- 文件 ≤ 1 MB、行数 ≤ 10000，超出返回 413；
- `name` 须满足 `^[a-z0-9_-]{1,40}$`，与内置数据集或已有数据集重名时返回 409；
- 校验失败（非数字、负数、失效时刻不单调、空文件等）返回 422，并带上核心库给出的原因；
- 原始数值原样入库，不做任何修正（红线 6）；校验和按内置数据集的同一规则计算。
- `POST /experiments` 要支持上传的数据集：从数据库读取观测，构造 `EventData` / `GroupedData` 后交给核心库。核心库可以为此增加“直接传入数据对象”的入口；`core` 仍然不能导入 `api`。

**Schema**（字段名即约定，类型以 openapi.yaml 为准）：

```text
Observations     { dataset, data_kind, unit, end_time: number|null,
                   events: [{index, time, interval}] | null,
                   groups: [{index, t_start, t_end, count}] | null }

Recommendation   { dataset, scope: "full_data"|"training_segment", n_used,
                   trend: TrendInfo,
                   mean_test: { direction: "increasing"|"decreasing"|"flat"|"undefined",
                                relative_change: number|null, consistent: boolean|null, note },
                   confidence: "high"|"medium"|"low"|"none",
                   recommended: [{ model, role: "primary"|"secondary", reasons: [string] }],
                   not_recommended: [{ model, reasons: [string] }],
                   evidence: [{ step, title, finding, conclusion }],
                   aic: [{ model, status, aic: number|null, log_lik: number|null }] }

RunDetail       += { curve: { t: number[], m: number[] } | null, curve_note: string|null }
DatasetSummary  += { source: "builtin"|"upload" }
```

如需增加 Alembic 迁移（例如 `datasets.source`、曲线存储），在 PR 中说明。

### 测试

| # | 内容 |
|---|---|
| A1 | 上传合法的间隔数据：201，详情、观测、推荐三个接口都能读到；在它上面跑一次留出评测成功 |
| A2 | 非数字、负数、空文件、超大文件、名称非法、与内置数据集重名：分别返回 422 / 413 / 409，且错误信息可读 |
| A3 | `curve`：GO 有 200 个点，且 m(t) 与核心库 `mean_value` 一致；BP 为 null 且有说明 |
| A4 | 推荐接口在 sys1 与 tohma 上的首选模型与 R1 一致 |
| A5 | openapi 契约测试通过；MySQL 8 的 CI 任务通过 |

### 验收条件

- [ ] A1–A5 通过；`docs/api/openapi.yaml` 已更新且经 Claude 审查
- [ ] README 的 API 一节补充上传说明与 CSV 格式示例

---

## 完成后

T5.1–T5.4 加上 Gemini 的 G5.1、G5.2 全部合并后，由用户决定是否打 **v0.5.0**。

## 本卡不要做的事

- 不做前端（`web/` 归 Gemini）。
- 不做 H4 结论卡（第 6 周）。
- 不根据测试段表现调整推荐规则、阈值或诊断方向的判定。
- 不在报告里写非本次运行产生的数字。
