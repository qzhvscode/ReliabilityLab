# 第 2 周任务卡（交给 GPT）

> 发布：Claude（主控）　执行：GPT　批准合并：用户
> 本周目标：**经典模型 JM / GO / MO 跑通，并与教材算例对上**。老师检查时能演示：“载入 NTDS → 三个模型估参 → 与教材第 85、88 页的参数一致 → 预测第 27~31 个失效 → 五项指标对照表 → 拟合曲线和预测对比图”。
> 开工前请阅读：`AGENTS.md`、`docs/rfc/RFC-001_总体方案与路线图.md` 第 4.3–4.5 节和第 5.3 节、`docs/adr/ADR-003`、`docs/adr/ADR-004`、`docs/research/textbook-verification.md`（本卡附带提交，下称“核对报告”）。如果与本卡冲突，以本卡为准，并在 PR 中指出冲突。

## 通用约定

- 第 1 周的约定继续有效：一张卡对应一个分支、一个 PR；Conventional Commits；不直接推送 main；不强制推送。
- 依赖：本周不新增运行时依赖，scipy 已经足够。确实需要时在 PR 中说明理由。
- **分层**：`models` 不得导入 `solvers` 和 `validation`（ADR-003），import-linter 必须通过。
- 每个公共函数和类都写类型注解与 docstring；公式实现处注明**教材式号和页码**，例如 `# 教材式 5.8，p85`。
- 数值结果一律返回模型的原始输出：不截断、不填充、不强制单调。无法给出的值返回明确的状态（见 T2.1）。
- 教材页码以《软件系统可靠性分析基础与实践（微课版）》为准，核对报告列有页码索引。

---

## T2.1 模型层接口、MLE 求解器与五项指标　`feat/T2.1-model-base`

### 要做什么

**1. `models/base.py`：模型层抽象（ADR-003 依赖倒置）**

```python
class FitStatus(StrEnum):
    OK = "ok"
    NOT_CONVERGED = "not_converged"
    AT_BOUNDARY = "at_boundary"            # 估计值贴在约束边界上（如 JM 的 N0 → n）
    NOT_IDENTIFIABLE = "not_identifiable"  # 似然无内点极大（如 GO 的 a → ∞）
    FAILED = "failed"

class PredStatus(StrEnum):
    OK = "ok"
    NO_FINITE_MEDIAN = "no_finite_median"  # NHPP：a − m(t) ≤ ln 2
    EXHAUSTED = "exhausted"                # JM：N0 − i ≤ 0
    NOT_FITTED = "not_fitted"

@dataclass(frozen=True)
class EstimationProblem:
    param_names: tuple[str, ...]
    neg_log_lik: Callable[[np.ndarray], float]   # 原始参数空间
    x0: np.ndarray
    bounds: tuple[tuple[float, float], ...]       # 可用 ±inf
    transform: Literal["log", "none"] = "log"     # 正参数建议在对数空间优化
    profile: Callable[[], np.ndarray] | None = None  # 可选：模型给出的解析/一维剖面解

class Solver(Protocol):
    def solve(self, problem: EstimationProblem) -> SolverResult: ...

@dataclass(frozen=True)
class SolverResult:
    x: np.ndarray; fun: float; converged: bool; n_iter: int
    at_boundary: bool; message: str; method: str

@dataclass(frozen=True)
class FitConfig:
    solver: Solver
    seed: int = 0

@dataclass(frozen=True)
class FitResult:
    model: str
    params: dict[str, float]
    std_err: dict[str, float] | None   # 由数值 Hessian 求得；不可求时为 None 并写入 warnings
    log_lik: float
    aic: float
    n_obs: int
    status: FitStatus
    warnings: tuple[str, ...]
    solver: str
    elapsed_s: float

@dataclass(frozen=True)
class IntervalForecast:
    index: int                 # 被预测的失效序号（从 1 开始）
    median: float | None       # 点预测；None 时 status 说明原因
    mean: float | None         # 均值；不存在（如 GO 有正概率永不失效）时为 None
    status: PredStatus

@dataclass(frozen=True)
class ModelCard:
    name: str; full_name: str; family: str
    assumptions: tuple[str, ...]; formulas: dict[str, str]   # 公式附教材式号
    params: dict[str, str]                                   # 参数含义

class ReliabilityModel(ABC):
    name: str
    family: Literal["classical", "ai", "timeseries"]
    def fit(self, data: EventData | GroupedData, config: FitConfig) -> FitResult: ...
    def predict(self, steps: int) -> list[IntervalForecast]: ...   # 冻结参数的多步预测，定义见 T2.2
    def predict_next(self, history: EventData) -> IntervalForecast: ...  # 冻结参数，条件于给定历史的下一间隔
    def metrics(self, actual: Sequence[float], predicted: Sequence[float | None]) -> "MetricSet": ...
    def describe(self) -> ModelCard: ...
```

- `fit()` 内部流程固定为：`estimation_problem(data)` → `config.solver.solve(problem)` → `_finalize()`。最后一步负责判定状态、计算标准误和 AIC = 2k − 2 ln L。
- `metrics()` 是课件要求的接口方法。按 ADR-003，模型层不能导入 validation 层，所以模型层只定义一个 `MetricsBackend` 协议，由上层注入（与 Solver 的做法相同）。**也可以**在 PR 中提出更简洁、但同样不违反分层的方案，并说明理由。
- 拟合失败**不抛异常**，返回 `status=FAILED` 的 FitResult，并在 warnings 中写明原因。这是为了满足课件“单个模型失败不影响其他模型”的要求。

**2. `solvers/mle.py`：MLE 求解器（算法层）**

- `MLESolver(method="L-BFGS-B", n_starts=5, seed=0)`：
  - 如果 problem 带 `profile`，优先调用，再以它的解为起点做一次局部优化来确认；
  - 否则在对数空间多起点优化，起点 = x0，加上按 seed 生成的若干扰动点；
  - 取负对数似然最小的结果。
- 收敛判定以 scipy 的 `success` 为准，并且要求梯度范数小于给定容差。解与任一边界的相对距离小于 1e-6 时，`at_boundary=True`。
- `solvers/__init__.py` 提供 `default_fit_config() -> FitConfig`。

**3. `validation/metrics.py`：五项指标（教材式 6.1–6.5，p98–99）**

```python
@dataclass(frozen=True)
class MetricSet:
    mae: float | None; ae: float | None; mspe: float | None; rmse: float | None; r2: float | None
    n_total: int          # 送入的点数
    n_used: int           # 实际参与计算的点数
    n_missing_pred: int   # 预测为 None（NO_FINITE_MEDIAN / EXHAUSTED 等）的点数
    n_ae_undefined: int   # 实测值为 0、无法计算 AE / MSPE 的点数（ADR-004）

def compute_metrics(actual, predicted) -> MetricSet: ...
```

- **严格按教材原式实现**：
  - MAE = (1/n) Σ|yᵢ − y′ᵢ|
  - AE = (1/n) Σ|(yᵢ − y′ᵢ)/yᵢ|：**存小数，不乘 100**，展示层再转成百分比
  - **MSPE = (1/n)·√(Σ((yᵢ − y′ᵢ)/yᵢ)²)**：注意 1/n 在根号外。这与常见定义不同，docstring 必须写明“依教材式 6.3”
  - RMSE = √((1/n) Σ(yᵢ − y′ᵢ)²)
  - R² = 1 − Σ(yᵢ − y′ᵢ)² / Σ(yᵢ − ȳ)²
- 预测为 None 的点不参与计算，计入 `n_missing_pred`。AE 和 MSPE 遇到实测值为 0 的点，只在这两项中剔除，计入 `n_ae_undefined`。**不允许加 epsilon，不允许静默剔除。**
- 可参与计算的点少于 1 个时，该指标为 None；R² 需要至少 2 个点，且实测值方差不为 0。

### 验收条件

- [ ] 指标手算例：actual=[1,2,4]、predicted=[2,2,2]，MAE=1，AE=0.5，MSPE=√(1+0+0.25)/3，RMSE=√(5/3)，R²=1−5/(14/3)。在测试中写出手算过程
- [ ] **教材表 6.4 的 AE 复现**：actual=[87,47,12,9]，各模型预测取表 6.4 前四行，`compute_metrics(...).ae` 依次为 GM(m=7) 1.3388、GM(m=9) 1.7880、JM 2.4388、GO 1.4796、MO 2.2632（容差 5e-5）。测试注释写明：教材 AE 只用了第 27–30 个失效（核对报告勘误 E5），且第 28 个实测值为 47（勘误 E1）
- [ ] 预测含 None、实测含 0 时，四个计数字段正确
- [ ] MLESolver 在一个已知解析解的问题上（如指数分布 λ 的 MLE = n/Σx）收敛到解析解，误差 < 1e-8
- [ ] lint-imports 通过：`models` 没有导入 `solvers` 和 `validation`

---

## T2.2 JM、GO、MO 三个模型与 NTDS 黄金测试　`feat/T2.2-classical-models`

依赖：T2.1 合并后开始。可以先在 T2.1 的分支基础上开发。

### 1. 黄金数据：`core/tests/golden/ntds/`

- `data.csv`：34 个失效间隔，列为 `index,interval,phase`，其中 phase 取 `development`（1–26）、`test`（27–31）、`user`（32）、`retest`（33–34）。
- **第 28 个间隔取 47，不是教材表 5.1 印的 7**（勘误 E1）。依据：
  - 教材表 5.2 中 384 − 337 = 47；
  - Jelinski & Moranda (1972) 的原始数据也是 47。
- `metadata.yaml`：写明来源（教材表 5.1 p86、表 5.2 p88；Jelinski & Moranda 1972）、单位 `days`、勘误 E1。
- 同时在 `datasets/processed/ntds/` 注册这份数据，使 `load_dataset("ntds")` 可用，不删失。

### 2. 三个模型：`models/jm.py`、`models/go.py`、`models/mo.py`

| 模型 | 教材 | 参数 | 输入 |
|---|---|---|---|
| JM | 5.1.1，式 5.1–5.8，p84–85 | N₀ > n − 1（实数）、φ > 0 | EventData |
| GO | 5.1.2，式 5.11–5.19，p86–88 | a > 0、b > 0 | EventData（式 5.14–5.16）；**GroupedData**（式 5.17–5.19） |
| MO | 5.1.3，式 5.20–5.25，p88–89 | λ₀ > 0、θ > 0 | EventData |

**似然函数**：
- 删失统一处理：EventData 的 `end_time = T` 可能大于 tₙ。
  - NHPP 的对数似然 = Σ ln λ(tᵢ) − m(T)。T = tₙ 时就是教材式 5.14。
  - JM 加上删失尾段的生存项 −φ(N₀ − n)(T − tₙ)。
- 测试要求：sys1（有删失）能拟合成功，并且删失项确实参与计算。用一个“同一数据去掉删失尾段，结果不同”的测试来证明。
- 零间隔（ADR-004）：JM 的似然对 xᵢ = 0 是良定义的，不做特殊处理。

**剖面解（`EstimationProblem.profile`）**：
- JM：用 brentq 解式 5.8 的一维方程求 N₀，再回代得 φ。
- GO：解式 5.16 的一维方程求 b，再回代得 a。
- MO：解式 5.24 求 β₁，再按式 5.25 得 θ 和 λ₀。

无内点解时不要硬算：
- JM 的方程无根时，返回 `AT_BOUNDARY` 或 `NOT_IDENTIFIABLE`。经典判据：Σ(i−1)xᵢ / Σxᵢ ≤ (n−1)/2 时 MLE 不存在有限解，即间隔整体**递减**（可靠性下降）时无有限解；间隔递增时有有限解。请在 docstring 中给出推导或文献依据。
- GO 的有限 MLE 存在性与 Laplace 趋势检验一致：失效强度整体不递减（如 sys1g，末段 u = +3.70）时，似然在 b → 0、a → ∞ 处取上确界，应返回 `NOT_IDENTIFIABLE`，不得输出参数。
- GO 的 b → 0 时 a → ∞，返回 `NOT_IDENTIFIABLE`。

**下一间隔预测（RFC 4.3）**：
- `predict_next(history)`：用**冻结参数**、以 history 的最后失效时刻 t 为条件。
  - NHPP：点预测取中位数，即解 m(t+x) − m(t) = ln 2。若 a − m(t) ≤ ln 2，返回 `NO_FINITE_MEDIAN`，median=None。GO 有正概率永不再失效，所以 mean=None；MO 的 mean 存在性请自行推导并写入 model-spec。
  - JM：第 i+1 个间隔 ~ Exp(φ(N₀ − i))，median = ln2/[φ(N₀ − i)]，mean = 1/[φ(N₀ − i)]。N₀ − i ≤ 0 时返回 `EXHAUSTED`。
- `predict(steps)`：冻结参数、不使用任何未来实测值的多步预测。
  - JM：第 n+k 个间隔的 mean = 1/[φ(N₀ − n − k + 1)]（教材表 6.4 用的就是这个式子）。
  - NHPP：第 n+k 个间隔的点预测 = m⁻¹(n+k) − m⁻¹(n+k−1)，即期望路径上的间隔；m⁻¹ 无定义（n+k ≥ a）时返回 `NO_FINITE_MEDIAN`。在 model-spec 中说明这是“期望路径”近似，不是条件中位数。

**额外方法**（经典模型，供绘图和后续结论卡使用）：`mean_value(t)`、`intensity(t)`、`reliability(x, t) = exp{−[m(t+x) − m(t)]}`。JM 提供分段常数的失效率和可靠度（式 5.1–5.4）。

### 3. model-spec 文档

按 `docs/model-spec/README.md` 的模板，写 `JM.md`、`GO.md`、`MO.md`，每个公式标注教材式号。另外：
- `docs/model-spec/GO.md` 中注明勘误 E2：教材正文写“前 28 个数据点”，实际用的是前 26 个；
- ISS 的均值函数分子在教材 p90 印成了 e^{bt}，应为 e^{−bt}。ISS 是第 3 周的内容，这里只需在 README 的“已知教材勘误”小节中列出。

### 4. 黄金测试：`core/tests/golden/test_ntds_classical.py`

参考值由 Claude 用两种独立方法复算（剖面方程求根 + Nelder–Mead 全局优化），两者一致。

| # | 测试 | 期望值 | 容差 | 来源 |
|---|---|---|---|---|
| G1 | GO，前 26 个失效时刻 | a = 33.993503，b = 0.00579016，ln L = −82.690150 | 相对 1e-5 | **教材 p88**：33.9935 / 0.00579（勘误 E2：实为 26 点） |
| G2 | JM，前 26 个间隔 | N₀ = 31.215872，φ = 0.00684937，ln L = −81.895792 | 相对 1e-5 | 与 Jelinski–Moranda 文献值 31.2 / 0.00685 一致。**教材 p85 给的 31.7734 / 0.00668 无法复现**（勘误 E3）。测试中写注释，不要为了凑教材值而改公式 |
| G3 | JM，全部 31 个间隔拟合后，第 i = 27…31 个间隔的分段失效率倒数 1/z(xᵢ) = 1/[φ(N₀ − i + 1)]（式 5.1，不是 `predict`） | 28.44、34.87、45.05、63.63、108.29 | 绝对 0.006 | **教材表 6.4 JM 列，p106**，属样本内回算（被预测点参与了拟合），只用于核对公式。拟合参数：N₀ = 31.424923，φ = 0.00648067。另断言 `predict(1)` 的 mean = 363.1365（第 32 项），`predict(2)` 第 2 项为 `EXHAUSTED` |
| G4 | MO，前 26 个失效时刻 | λ₀ = 0.19074574，θ = 0.04273984，ln L = −83.087378 | 相对 1e-5 | 教材未给数值，以 Claude 复算为回归基准 |
| G5 | 前 26 点拟合后，第 27 个间隔的条件中位数 | JM 19.402056（mean 27.991250）；GO 15.665539；MO 11.205288 | 相对 1e-5 | Claude 复算 |
| G6 | 剖面解与多起点数值优化（不传 profile）的结果一致 | 三个模型的参数差 < 1e-5（相对） | — | 自洽性 |

另需单元测试：
- GO 的分组似然：用固定种子仿真 GO 过程，按区间分组后，分组 MLE 与事件 MLE 的参数相对差 < 15%（n ≈ 200）；
- 构造一个使 JM 无有限解的序列（间隔整体**递减**，如 10, 9, …, 1），断言 `status != OK`，并且没有输出看似正常的参数；同时用递增序列 1, 2, …, 10 断言有有限解；
- `NO_FINITE_MEDIAN`、`EXHAUSTED` 各至少一个触发用例。

### 验收条件

- [ ] G1–G6 全部通过
- [ ] sys1（有删失）三个模型拟合成功；tohma（分组，仅 GO，末段 u = −18.3）拟合成功；sys1g（分组，仅 GO）返回 `NOT_IDENTIFIABLE` 且参数为空。结果写入 PR 描述
- [ ] 三份 model-spec 齐全，式号与代码 docstring 一致
- [ ] 覆盖率：`reliabilitylab.models` ≥ 90%

---

## T2.3 课件榜、教材复现模式与命令行　`feat/T2.3-course-board`

依赖：T2.2 合并后开始。

### 背景（请仔细读核对报告第 5 节）

教材表 6.4 的 JM 预测是**用全部 31 个点拟合后**再“预测”第 27–31 个，被预测的数据参与了拟合。这违反 AGENTS.md 红线 4。

处理原则：**能复现教材，但不把教材口径当作正式评测。**两种口径并列输出，正式结论只用留出口径。

### 要做什么

**1. `validation/holdout.py`：课件榜（留出评测）**

```python
@dataclass(frozen=True)
class HoldoutSpec:
    n_train: int                       # 训练段长度，如 NTDS 取 26
    n_test: int                        # 测试段长度，如 5
    mode: Literal["multistep", "conditional"] = "conditional"
    # multistep：predict(n_test)，完全不看测试段实测值
    # conditional：对第 j 个测试点，冻结参数并以实测的 t_{j-1} 为条件，调用 predict_next（不重新拟合）
    # 两种模式都只用训练段估计参数

def run_holdout(model, data, spec, config) -> HoldoutResult: ...
```

`HoldoutResult` 包含：FitResult、逐点表（index、actual、median、mean、status）、MetricSet。

**2. `validation/textbook.py`：教材复现模式**

- `replicate_table_6_4(config)`：在 NTDS 上用前 31 个点拟合 JM，用第 27–31 个间隔的分段失效率倒数 1/[φ(N₀ − i + 1)] 复现表 6.4 的 JM 列（样本内回算，不是 `predict`）；AE 按教材口径只用前 4 个点。
- 输出对象和报告中**必须带标记** `leakage=True`，并附说明文字：“教材口径：被预测点参与了拟合，仅用于复现核对，不作为模型优劣依据”。
- GO、MO 两列核对报告没能完全复现（MO 列疑似错位），**不要求复现**，在函数 docstring 中说明原因。

**3. 命令行**

- `rlab fit <dataset> --model jm|go|mo [--n-train N]`：打印参数、标准误、ln L、AIC、状态、警告。
- `rlab board course <dataset> --n-train 26 --n-test 5 [--mode conditional|multistep] [--out reports/]`：三个模型的逐点预测表和五项指标对照表，输出到终端，并保存为 CSV（utf-8-sig）。
- `rlab board textbook`：复现表 6.4 的 JM 列，并与教材值并排显示差值。

**4. 图（`viz/model_plots.py`，沿用第 1 周的中文字体回退）**

- **累计失效拟合曲线**：实测阶梯图 + 各模型 m(t) 曲线；训练段和测试段用竖线分开。
- **失效间隔预测对比图**：x 轴为失效序号；实测用实线，预测用虚线（课件 P61 的要求）；图例写出模型名和 RMSE；NO_FINITE_MEDIAN 的点用空心标记画在顶部，并在图注中说明。

`rlab board course ... --out` 时同时生成这两张图。

### 验收条件

- [ ] `rlab board textbook` 输出的 JM 五个值与教材的差都 ≤ 0.006，AE 与 2.4388 的差 ≤ 5e-5，输出中可见 leakage 标记
- [ ] `rlab board course ntds --n-train 26 --n-test 5` 在两种 mode 下都能运行。**请把两张指标表都贴在 PR 描述里**，Claude 会据此撰写“教材口径 vs 留出口径”的对比分析
- [ ] `rlab board course sys1 --n-train 100 --n-test 36` 能运行；有 `NO_FINITE_MEDIAN` 时，表中单独列出计数
- [ ] 两张图生成，中文无乱码；图中的预测值与 CSV 一致（测试中抽查）
- [ ] 集成测试 `core/tests/integration/test_board_cli.py` 通过

---

## 修订记录

- 2026-11-03：根据 T2.2 实测修订三处验收口径（PR #16 的反馈）。① G3 改为分段失效率倒数的样本内回算，原写法 `predict(5)` 实际预测的是第 32–36 项；② JM 无有限解的例子由“递增”更正为“递减”；③ sys1g 上 GO 应返回 `NOT_IDENTIFIABLE`，分组数据的成功拟合改用 tohma。

## 本周不要做的事

- 不做 ISS、GM(1,1)、ARIMA、BP、SVR（第 3 周）。
- 不做滚动一步预测框架 H1（第 3 周），但 `predict_next` 的接口要为它留好。
- 不写数据库和 API。
- 不要为了凑出教材数值而修改公式或数据。对不上时如实报告，核对报告已经说明了哪些可以复现、哪些不能。
