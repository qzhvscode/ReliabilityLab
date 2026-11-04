# 第 3 周任务卡（一）：ISS、ARIMA、BP、SVR（交给 GPT）

> 发布：Claude（主控）　执行：GPT　批准合并：用户
> 本卡目标：把模型从 3 个扩到 7 个，覆盖课件三类模型。老师检查时能演示：“tohma 上 ISS 明显优于 GO → ARIMA 自动定阶 → BP、SVR 用滑动窗口预测失效间隔 → 七个模型在同一张留出评测表里比较”。
> **本卡不含** GM(1,1)（等教材算例原页）、H1 滚动一步预测、MySQL 与 API。这三项另发第 3 周任务卡（二）。
> 开工前请阅读：`AGENTS.md`、`docs/rfc/RFC-001_总体方案与路线图.md` 第 4 节、`docs/adr/ADR-003`、`docs/adr/ADR-004`、`docs/research/textbook-verification.md`、`docs/tasks/W2_GPT_任务卡.md`（了解已有接口）。如果与本卡冲突，以本卡为准，并在 PR 中指出冲突。

## 通用约定

- 第 1、2 周的约定继续有效：一张卡一个分支、一个 PR；Conventional Commits；提交和 PR 不加 AI 署名；不推送 main，不强制推送。
- **新增依赖**：`statsmodels>=0.14`（ARIMA、ADF 检验、Ljung–Box 检验）和 `scikit-learn>=1.4`（BP、SVR）。这两个都是课件 P10 指定的库，在 T3.2 的 PR 中加入 `core/pyproject.toml` 的 `dependencies`。
- **分层**：
  - 模型训练属于模型层；
  - 超参数寻优（网格、PSO）属于**算法层** `solvers/`，以“包装模型 fit”的方式实现（ADR-003）；
  - `models` 不得导入 `solvers` 和 `validation`。
- **预测目标统一为“下一个失效间隔”**（RFC 的 H1 主靶）。教材 BP 例题预测的是失效时刻，我们统一换算成间隔：间隔 = 预测时刻 − 上一次失效时刻。
- **科学红线在本周的具体含义**：
  1. **归一化、窗口统计量只能用训练段计算**，测试段的最大最小值不得参与，否则就是数据泄漏；
  2. **超参数只能用训练段内部、按时间顺序切出的验证尾段来选**，测试段不参与任何选择；
  3. **回归模型可能预测出负的间隔，不得截断成 0**。原样保留，在 `IntervalForecast.reason` 中写明 `negative_interval`，评测表增加 `n_negative` 列计数；
  4. **零间隔不得取对数**（ADR-004），归一化用线性变换；
  5. 随机过程（BP 初始化、PSO）必须固定种子，种子写入 `FitResult.params` 或 warnings。
- 每个模型都要写 `docs/model-spec/<模型>.md`，按模板写出完整公式（不只是式号）、伪代码和失败状态；同时在 `cli.py` 的模型注册表中登记，使 `rlab fit` 和 `rlab board course` 可以使用。

---

## T3.1 Inflection S 型模型（ISS）　`feat/T3.1-iss`

依赖：无，可以最先做。

### 要做什么

在 `models/iss.py` 中实现 ISS，继承 `NHPP`，接口与 GO 一致。

| 项 | 内容 | 教材 |
|---|---|---|
| 均值函数 | m(t) = a(1 − e^(−bt)) / (1 + βe^(−bt)) | 5.1.4，p89–90 |
| 失效强度 | λ(t) = ab(1 + β)e^(−bt) / (1 + βe^(−bt))² | p90 |
| 参数 | a > 0（期望总故障数）、b > 0（检测率）、β ≥ 0（拐点因子） | 式 5.26 中 b(t) = b / (1 + βe^(−bt)) |
| 事件似然 | Σ ln λ(tᵢ) − m(T)，T 为观测截止时刻（含删失） | 式 5.29 |
| 分组似然 | Σ [nₖ ln Δmₖ − Δmₖ − ln nₖ!]，Δmₖ = m(eₖ) − m(eₖ₋₁) | 式 5.30 |

**注意教材勘误**：p90 的均值函数分子印成了 e^(bt)，应为 e^(−bt)，已记录在 `docs/model-spec/README.md`。

**估计方法**：
- 给定 (b, β) 时 a 有闭式解：a = n / F(T)，其中 F(t) = (1 − e^(−bt)) / (1 + βe^(−bt))，分组数据取 T = 最后一个区间的右端点；
- 对 (ln b, ln β) 做二维数值优化（作为 `profile`），再交给 MLESolver 做三维确认。

**边界情形**：
- β → 0 时 ISS 退化为 GO。如果估计的 β 贴在下界，返回 `AT_BOUNDARY`，reason 写明“β→0，ISS 退化为 GO”。参数照常给出，因为此时的值就是 GO 的 MLE，是有意义的；
- b → 0 或 a → ∞ 时返回 `NOT_IDENTIFIABLE`。

**预测**：沿用 NHPP 基类的条件中位数和期望路径。`inverse_mean` 解析可得：t = −ln[(1 − y)/(1 + βy)] / b，其中 y = count / a；count ≥ a 时返回 None。

### 黄金测试（参考值由 Claude 用两种方法独立计算：剖面二维 Nelder–Mead + 三维直接优化，结果一致）

| # | 数据 | 期望 | 容差 |
|---|---|---|---|
| I1 | NTDS 前 26 点 | a = 27.217075，b = 0.017617425，β = 2.7825985，ln L = −82.071018 | 相对 1e-5 |
| I2 | tohma（分组） | a = 482.021371，b = 0.070210484，β = 4.1460533，ln L = −317.927272 | 相对 1e-5 |
| I3 | sys1g（分组） | a = 153.350492，b = 0.061858716，β = 47.267725，ln L = −172.656505 | 相对 1e-4 |
| I4 | sys1（含删失） | β 贴下界，状态 `AT_BOUNDARY`；a、b 与 GO 的 141.9331、3.48084e-5 一致，ln L = −975.3637 | 相对 1e-4 |
| I5 | AIC 对比 | tohma：ISS 641.85 < GO 723.76；NTDS：ISS 170.14 > GO 169.38 | 绝对 0.01 |

I5 是本周最重要的演示结论：**趋势检验判为 S 型的 tohma，ISS 的 AIC 比 GO 低 80 以上；增长型的 NTDS 和 sys1，ISS 没有优势，甚至退化为 GO。** 请把这一对比写进 PR 描述。

另外，GO 在 sys1g 上不可识别，而 ISS 在 sys1g 上有有限解（I3）。在 model-spec 中解释原因：sys1g 的强度先升后降，指数递减的 GO 无法描述，S 型的 ISS 可以。

### 验收条件

- [ ] I1–I5 通过
- [ ] β 下界情形、`NOT_IDENTIFIABLE` 情形、未拟合时 `NOT_FITTED` 各有测试
- [ ] `rlab fit tohma --model iss` 能运行
- [ ] `docs/model-spec/ISS.md` 写出完整公式、a 的闭式解推导和伪代码

---

## T3.2 数据驱动模型公共基础 + ARIMA　`feat/T3.2-arima`

依赖：无，可与 T3.1 并行；T3.3、T3.4 依赖本卡。

### 1. 公共基础（`models/base.py` 与新文件 `models/datadriven.py`）

**(1) `IntervalForecast` 增加评分值字段**（处理 PR #18 审查意见 S1）

```python
basis: Literal["conditional_median", "expected_path", "regression_point", "recursive_point"]
point: float | None      # 评测时实际使用的值，由模型按自己的 basis 填写
```

- JM、NHPP 现有的 `predict` 和 `predict_next` 改为填写 `point`：conditional_median 填中位数；expected_path 中 JM 填 mean，NHPP 填路径增量；
- `validation/holdout.py` 改为只读 `forecast.point`，**删除按模型名判断的分支**；
- 已有测试全部保持通过。

**(2) `DataDrivenModel(ReliabilityModel)`**：不基于似然的模型的基类。

- `estimation_problem` 抛出 `TypeError("data-driven model has no likelihood")`；`fit` 由子类重写，异常同样映射为 `FAILED`，并保存 `fit_result`；
- 只接受 `EventData`，使用 `data.intervals` 作为序列；
- `FitResult.log_lik`、`aic` 不适用时为 NaN（ARIMA 有真实值则照填），`params` 记录超参数、训练段长度和种子；
- `predict_next(history)`：冻结参数，用 history 的间隔序列给出下一个间隔，basis = `regression_point`；
- `predict(steps)`：冻结参数，递推多步，把前一步的预测值作为下一步的输入，basis = `recursive_point`；
- 负预测值按“通用约定”第 3 条处理：不截断，在 reason 中标注。

**(3) 滑动窗口工具**（`models/datadriven.py` 中的函数）：

`make_windows(series, d) -> (X, y)`：第 i 个样本的输入为 xᵢ₋d … xᵢ₋₁，目标为 xᵢ。对应课件 P32 和教材表 6.6。

**(4) 评测表扩展**：`rlab board course` 增加 `--models` 参数（默认为全部已注册模型），指标表增加 `basis`、`n_negative` 两列。

### 2. ARIMA（`models/arima.py`，教材 6.2.1，式 6.7–6.16，p101–104）

**建模四步**（课件 P43）：

| 步骤 | 做法 |
|---|---|
| ① 平稳性检验 | 对间隔序列依次尝试 d = 0、1、2：做 ADF 检验（课件 P48，`statsmodels.tsa.stattools.adfuller`），取 p < 0.05 的最小 d；同时报告教材用的**游程检验**统计量 Z（以中位数为界，\|Z\| < 1.96 视为平稳）。游程检验自行实现，放在 `data/stationarity.py`，并写一个手算测试 |
| ② 模型识别 | 计算差分后序列的 ACF、PACF，结果放进 `params` 供作图，不用它们自动定阶 |
| ③ 参数估计与定阶 | 对 p, q ∈ {0, 1, 2, 3} 网格拟合，**按 AIC 取最小**（课件 P46），同时记录 SC（BIC）；两者选择不一致时以 AIC 为准，并在 warnings 中注明。d = 0 时带常数项，d ≥ 1 时不带 |
| ④ 模型检验 | 检查特征根是否都在单位圆外（平稳、可逆），不满足时在 warnings 中注明；残差做 Ljung–Box 白噪声检验（滞后阶数 min(10, n/5)），p < 0.05 时在 warnings 中注明“残差非白噪声” |

**预测**：
- `predict_next(history)`：用**已拟合的参数**对 history 序列做滤波后预测 1 步（statsmodels 的 `results.apply(new_endog)`），**不重新估计参数**；
- `predict(steps)`：`results.forecast(steps)`。

**状态**：网格全部拟合失败时返回 `FAILED`；最优模型收敛告警（`ConvergenceWarning`）时返回 `NOT_CONVERGED`，并记录告警内容。**不要用全局过滤屏蔽告警。**

**教材例题说明**：教材的 ARMA(1,1) 例题（X′ₜ = −0.3114X′ₜ₋₁ + εₜ − 0.6966εₜ₋₁）所用的 160 组数据没有给出，无法做黄金测试。在 model-spec 中注明，改用下面的仿真测试。

### 测试

| # | 内容 | 期望 |
|---|---|---|
| A1 | AR(1) 仿真（φ = 0.6，n = 500，种子 0） | d = 0，选中模型含 AR 项，AR 系数估计在 0.6 ± 0.1 内 |
| A2 | 随机游走仿真（n = 300） | 选中 d = 1 |
| A3 | 白噪声仿真（n = 300） | 选中阶数 p + q ≤ 1，Ljung–Box p > 0.05 |
| A4 | 游程检验手算例 | 8 个数的小例子，在测试中写出手算过程 |
| A5 | 冻结参数 | 调用 `predict_next` 前后，`fit_result.params` 不变 |
| A6 | sys1 前 100 点训练、后 36 点测试 | 能运行；把选中阶数、AIC、Ljung–Box p 值、负预测个数写进 PR 描述 |

### 验收条件

- [ ] 公共基础的 (1)–(4) 完成，PR #18 遗留的 S1 已解决
- [ ] A1–A6 通过
- [ ] `docs/model-spec/ARIMA.md` 写出四步流程、定阶规则和检验方法

---

## T3.3 BP 神经网络　`feat/T3.3-bp`

依赖：T3.2 合并后开始。

### 1. 模型（`models/bp.py`，教材 6.3.1，式 6.28–6.35，p107–110）

- 用 `sklearn.neural_network.MLPRegressor`（课件 P33）：`hidden_layer_sizes=(k,)`、`activation="tanh"`、`max_iter=2000`、`random_state=seed`。样本量小，优化器用 `solver="lbfgs"`，在 model-spec 中说明理由；
- 输入是前 d 个间隔，输出是下一个间隔。默认 d = 5（教材“d = 5 时能达到较好的预测效果”），k = 10；
- 归一化：输入和输出都用**训练段**的最小、最大值线性映射到 [−1, 1]，与 tanh 的值域一致。预测后用同一组参数反变换；
- 收敛：`ConvergenceWarning` 映射为 `NOT_CONVERGED`，记录在 warnings 中，此时预测返回 `NOT_FITTED`；
- 训练样本数少于 2d 时返回 `FAILED`，reason 写明“样本不足以训练 BP”。

### 2. 超参数寻优（`solvers/tuning.py`，算法层）

- `TimeSeriesTuner`：在训练段内部按时间顺序切出最后 20% 的窗口样本作为验证尾段，其余用于训练候选模型；
- 适应度采用教材式 6.55：验证尾段上的平均相对误差 (1/m) Σ\|(ŷᵢ − yᵢ)/yᵢ\|。实测值为 0 的点剔除并计数（ADR-004），不加 epsilon；
- BP 网格：d ∈ {3, 4, 5, 6, 8}，k ∈ {5, 10, 20}。选出最优组合后，用**整个训练段**重新训练；
- 寻优结果（候选表、最优组合、适应度）写入 `FitResult.params`；
- **测试段不得出现在寻优的任何环节**。测试中用一个只接收训练段的包装来证明这一点：给 tuner 传入 n_train 个间隔，断言内部所有索引都小于 n_train。

### 3. 教材数据集

把教材表 6.5（某液压控制软件前 45 次失效的失效时刻，p110）登记为数据集 `hydraulic45`：
- `datasets/processed/hydraulic45/`，口径为失效时刻，单位写 `unknown`，metadata 中注明“原书未给出单位”和来源页码；
- 数据（共 45 个）：500, 800, 1000, 1100, 1210, 1320, 1390, 1500, 1630, 1700, 1890, 1960, 2010, 2100, 2150, 2230, 2350, 2470, 2500, 3000, 3050, 3110, 3170, 3230, 3290, 3320, 3350, 3430, 3480, 3495, 3540, 3560, 3720, 3750, 3795, 3810, 3830, 3855, 3876, 3896, 3908, 3920, 3950, 3975, 3982。

**与教材表 6.7 的对照（不作为黄金测试）**：教材用前 35 个样本训练、后 5 个检验，预测的是失效时刻：3893.06、3917.43、3933.89、3950.71、3967.52（实测 3908、3920、3950、3975、3982）。神经网络的结果依赖初始化，教材用的网络结构（文中写“输入层 6 个节点、两个隐层分别 500 和 300 个节点”）与 d = 5 的窗口描述也不一致，**无法逐值复现**。请用 d = 5、前 40 个失效训练、后 5 个测试，把我们的预测换算成失效时刻与教材并列，写进 PR 和 model-spec，并注明以上差异。

### 测试

| # | 内容 | 期望 |
|---|---|---|
| B1 | 可复现 | 同一种子拟合两次，预测完全相同；换种子后预测不同 |
| B2 | 归一化无泄漏 | 修改测试段数值，训练得到的归一化参数和模型预测都不变 |
| B3 | 寻优只用训练段 | 见上文“超参数寻优”中的索引断言 |
| B4 | 负预测 | 构造会产生负预测的情形（或直接注入一个输出负值的假模型），断言不被截断，reason 为 `negative_interval` |
| B5 | 样本不足 | 训练样本少于 2d 时返回 `FAILED` |
| B6 | sys1、sys3 | sys1 100/36 和 sys3 25/13 能运行。把两组指标写进 PR 描述，**sys3 的结果如实报告，即使很差也不要调参凑结果**（RFC 风险表：小样本下 BP 表现差是结论，不是 bug） |

### 验收条件

- [ ] B1–B6 通过
- [ ] `hydraulic45` 已登记，与教材表 6.7 的对照写入 PR
- [ ] `docs/model-spec/BP.md` 写出网络结构、式 6.28–6.35 对应关系、归一化公式和伪代码

---

## T3.4 SVR + PSO 参数寻优　`feat/T3.4-svr-pso`

依赖：T3.3 合并后开始（复用 `TimeSeriesTuner`）。

### 1. 模型（`models/svr.py`，教材 6.3.2，式 6.36–6.57，p111–117）

- 用 `sklearn.svm.SVR(kernel="rbf", C=C, epsilon=ε, gamma=1/(2σ²))`。核函数按教材式 6.52：K(xᵢ, x) = exp(−‖xᵢ − x‖² / (2σ²))，所以 gamma 与 σ 的换算要写进 docstring；
- 输入是前 m 个间隔，默认 m = 5（教材“m 一般取 5–15”）；
- 归一化按教材式 6.54：t′ = 0.8(t − t_min)/(t_max − t_min) + 0.1，映射到 [0.1, 0.9]；t_min、t_max **只用训练段**；反变换按式 6.57；
- 训练段最大值等于最小值时返回 `FAILED`。

### 2. PSO（`solvers/pso.py`，算法层，教材式 6.56）

```text
vᵢ ← w·vᵢ + c₁r₁(pbestᵢ − xᵢ) + c₂r₂(gbest − xᵢ)
xᵢ ← xᵢ + vᵢ
```

- 通用最小化器：`ParticleSwarm(n_particles=20, n_iter=50, w=0.7, c1=2.0, c2=2.0, seed=0).minimize(f, bounds)`。c₁ = c₂ = 2 取自教材；w 教材未给出，取 0.7，在 docstring 中注明；
- 搜索在对数空间进行：ln C ∈ [ln 0.1, ln 1000]，ln σ ∈ [ln 0.01, ln 10]；ε 固定为 0.01（作为超参数记录）；
- 速度限制为搜索区间宽度的 20%。粒子越界时位置夹回边界：这是搜索过程的约束，不是对模型输出的修饰；
- 返回最优位置、最优适应度、每代最优适应度曲线（`history`，供以后作图）、实际迭代次数。

### 3. SVR 寻优

- 复用 T3.3 的 `TimeSeriesTuner`，适应度同样用式 6.55；
- 在 (C, σ) 上用 PSO 寻优（教材图 6.12 的流程），再用整个训练段重新训练；
- 同时提供网格搜索作为对照（C ∈ {0.1, 1, 10, 100, 1000}，σ ∈ {0.01, 0.1, 1, 10}），在 PR 中比较两者的适应度和耗时。

### 测试

| # | 内容 | 期望 |
|---|---|---|
| S1 | PSO 求球函数 Σx² 的最小值（二维，区间 [−5, 5]） | 最优值 < 1e-6，同一种子两次结果相同 |
| S2 | PSO 求 Rosenbrock 函数最小值 | 最优点在 (1, 1) ± 0.05 内（必要时增加迭代次数，并在测试中注明） |
| S3 | 归一化 | 式 6.54 把训练段最小值映射为 0.1、最大值映射为 0.9；测试段数值可以超出 [0.1, 0.9]，**不得截断** |
| S4 | 寻优只用训练段 | 同 B3 |
| S5 | 可复现 | 同一种子的 PSO 寻优和预测完全相同 |
| S6 | sys1、sys3 | 与 B6 相同的两组评测，并与 BP 对比，写进 PR。课件 P29 说 SVR “小样本下泛化性能好”，请如实报告 sys3 上是否成立 |

### 验收条件

- [ ] S1–S6 通过
- [ ] `docs/model-spec/SVR.md` 写出 ε-不敏感损失（式 6.43）、对偶形式（式 6.44–6.51）的要点、核函数、归一化、PSO 流程和伪代码
- [ ] `rlab board course sys1 --n-train 100 --n-test 36` 输出 7 个模型（JM、GO、MO、ISS、ARIMA、BP、SVR）的指标表，包含 `basis`、`n_used`、`n_negative` 列。**请把这张表贴在 PR 描述里**

---

## 本卡不要做的事

- 不做 GM(1,1)：教材算例的原页还没找到，等用户拍照后另发任务卡。
- 不做 H1 滚动一步预测、MySQL 建表、FastAPI：属于第 3 周任务卡（二）。
- 不要为了让 BP、SVR 在小样本上“看起来好”而用测试段调参，或者反复换种子挑结果。
- 不要截断、平滑或替换任何模型的预测值。
