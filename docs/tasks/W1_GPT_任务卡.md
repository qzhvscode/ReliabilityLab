# 第 1 周任务卡（交给 GPT）

> 发布：Claude（主控）　执行：GPT　批准合并：用户
> 本周目标：**数据层完工**，老师检查时能演示"导入真实失效数据 → 自动识别口径 → 趋势检验 → 给出数据特征结论"。
> 开工前请完整阅读：仓库根目录 `AGENTS.md`、`docs/rfc/RFC-001_总体方案与路线图.md` 第 3、4、5 节、`docs/adr/` 全部 ADR。若与本卡冲突，以本卡为准，并在 PR 中指出冲突。

## 通用约定（三张卡都适用）

- 环境：Python 3.12，依赖仅限 numpy / scipy / pandas / matplotlib / pyreadr / pyyaml / typer（CLI）/ pytest。如需新增依赖，在 PR 中说明理由。
- 代码位置：`core/src/reliabilitylab/`，测试位置：`core/tests/`。仓库骨架已提供 `core/pyproject.toml`（含依赖、ruff、import-linter 分层契约）和各层空子包，直接在其中添加代码；安装方式 `pip install -e "core[dev,data]"`。
- 提交前本地运行：`pytest core`、`ruff check core`、`ruff format --check core`、`lint-imports --config core/pyproject.toml`，CI 会执行同样的检查。
- T1.3 的绘图代码放在 `viz/`（展示层），命令行放在 `cli.py`；`data/` 不得导入 `viz/`，否则分层检查会失败。
- 全部公共函数和类写类型注解与 docstring（中文或英文均可，同一文件内保持一致）。
- **禁止**静默修改数据：异常值只标记，不删除，不替换。
- 每张卡单独一个分支、一个 PR。PR 描述需包含：完成内容、测试命令与输出、已知问题。
- 如果你无法直接操作仓库，请按"文件路径 + 完整文件内容"的形式输出全部文件，用户会代为提交。

---

## T1.1 数据契约与数据读取　`feat/T1.1-data-contracts`

### 要做什么

在 `reliabilitylab/data/` 中实现：

1. **两种标准数据形态**（不可变 dataclass，构造时校验）：
   ```python
   @dataclass(frozen=True)
   class EventData:
       times: np.ndarray          # 累计失效时刻，单调不减（允许相同时刻，见 ADR-004），>= 0 且 times[-1] > 0
       end_time: float            # 观测截止时刻，>= times[-1]；无删失时等于 times[-1]
       unit: str                  # 如 "cpu_seconds", "hours", "days"
       meta: DatasetMeta
       @property
       def intervals(self) -> np.ndarray: ...   # 由 times 差分得到的失效间隔
       @property
       def n(self) -> int: ...

   @dataclass(frozen=True)
   class GroupedData:
       edges: np.ndarray          # 长度 K+1，严格递增，edges[0] 通常为 0
       counts: np.ndarray         # 长度 K，非负整数
       unit: str
       meta: DatasetMeta
   ```
   `DatasetMeta` 包含：name、source、license、data_kind（原始口径）、censored（bool）、notes。

2. **原始口径枚举** `DataKind`：`INTERFAILURE_TIMES`、`FAILURE_TIMES`、`GROUPED_COUNTS`、`CUMULATIVE_COUNTS`。

3. **转换函数**：
   - `from_intervals(intervals, censor_time=None, ...) -> EventData`（累加得到失效时刻；`censor_time` 是最后一次失效之后的无失效时长）
   - `from_failure_times(times, end_time=None, ...) -> EventData`
   - `from_grouped(edges, counts, ...) -> GroupedData`；`from_cumulative(times, cum_counts, ...) -> GroupedData`（累计计数做差分，出现负差分时报错）
   - `EventData.to_grouped(edges) -> GroupedData`（允许）
   - **不提供** GroupedData → EventData 的转换。

4. **文件读取** `load_table(path, kind=None, column=None)`：支持 CSV / XLSX。`kind=None` 时调用口径识别。

5. **口径识别** `infer_kind(values) -> (DataKind, confidence, reasons)`：
   - 全为非负且单调不减 → 很可能是 `FAILURE_TIMES`；
   - 全为正且非单调 → 很可能是 `INTERFAILURE_TIMES`；
   - 全为非负整数 → 可能是 `GROUPED_COUNTS`；
   - 返回判断理由列表，**不确定时 confidence 设低，并在理由中说明**，不要擅自决定。

6. **预处理日志** `PreprocessLog`：记录每一步操作（读取、口径识别结果、单位换算、异常标记），可导出为 JSON。

7. **异常标记** `flag_outliers(intervals, method="iqr" | "mad") -> np.ndarray[bool]`：只返回标记数组。

### 验收条件

- [ ] `from_intervals([3, 30, 113], censor_time=50)` 得到 `times=[3, 33, 146]`、`end_time=196`
- [ ] `from_failure_times([5, 3, 8])` 抛出 `ValueError`（时刻递减）
- [ ] `from_intervals([3, 0, 5])` 正常构造，`times=[3, 3, 8]`，`PreprocessLog` 中有一条零间隔警告，并记录其位置（ADR-004）
- [ ] `from_cumulative([1, 2, 3], [2, 5, 4])` 抛出 `ValueError`（累计计数下降）
- [ ] `infer_kind` 对单调序列和非单调序列分别给出正确口径，并对 `[1, 2, 3, 4]` 这种模棱两可的序列给出低 confidence
- [ ] `pytest core/tests/unit/test_data_*.py` 全部通过，覆盖率 ≥ 90%（`pytest --cov=reliabilitylab.data`）

---

## T1.2 真实数据集提取　`feat/T1.2-dataset-extraction`

### 背景

主数据源是 R 包 [SwReliab/Rsrat](https://github.com/SwReliab/Rsrat)（MIT 许可）中的 `data/dacs.rda`。根据其文档 `man/dacs.Rd`：

- `sys1, sys2, sys3, sys4, sys5, sys6, sys14c, sys17, sys27, sys40, ss1a, ss1b, ss1c, ss2, ss3, ss4`：**CPU 时间失效间隔**，**最后一个负值表示最后一次失效之后无失效的时长**（右删失）；
- 带 `g` 后缀的同名数据（如 `sys1g`）：按工作日分组的失效计数；
- `tohma`：Tohma 收集的按测试分组的失效计数。

### 要做什么

1. `datasets/scripts/extract_rsrat.py`：
   - 从固定 commit 下载 `dacs.rda`（脚本中写死 commit hash 和 URL，并校验下载文件的 SHA-256）；
   - 用 `pyreadr` 读取全部对象；
   - 对每个数据集输出 `datasets/processed/<name>/data.csv` 和 `metadata.yaml`；
   - 间隔数据：负的末尾值转为 `censor_time`（取绝对值）写入 metadata，**不写入数据列**；
   - 分组数据：如果文件中没有显式区间，按"第 k 个工作日 = 区间 (k−1, k]"处理，并在 metadata 中注明这一假设。
2. `metadata.yaml` 字段：`name, source_url, source_commit, license, original_collector, citation, data_kind, unit, n_failures, censor_time, n_zero_intervals, zero_interval_indices, sha256, notes`（零间隔字段见 ADR-004）。
   - 核对基准：sys1 零间隔 3 个（第 33、61、104），sys2 为 2 个，sys3 为 1 个，sys4 为 3 个，sys5 为 21 个，其余为 0。
3. 引用信息：Musa, J. D. (1979). *Software Reliability Data*. Bell Telephone Laboratories / DACS；以及 Rsrat 包的引用。
4. `datasets/raw_sources.md`：说明数据来源、许可、提取方法。
5. `reliabilitylab.data.registry`：`list_datasets()` 和 `load_dataset("sys1") -> EventData | GroupedData`，从 `datasets/processed/` 读取。

### 验收条件

- [ ] 运行 `python datasets/scripts/extract_rsrat.py` 后生成全部数据集目录，重复运行结果完全一致（SHA-256 不变）
- [ ] `load_dataset("sys1").n == 136`（与文档一致）；`sys2` 为 54，`sys3` 为 38，`sys17` 为 38，`sys40` 为 101
- [ ] 每个数据集的 `n_failures` 与 `man/dacs.Rd` 文档一致；**如有不一致，不要修改数据，在 PR 中列出差异**
- [ ] `sys1` 与 `sys1g` 的失效总数一致，或者在 PR 中说明不一致的原因
- [ ] 测试 `core/tests/integration/test_registry.py` 通过

---

## T1.3 趋势检验、EDA 与命令行　`feat/T1.3-trend-eda-cli`

依赖：T1.1、T1.2 合并之后开始。

### 要做什么

在 `reliabilitylab/data/trend.py` 和 `reliabilitylab/data/eda.py` 中实现：

1. **滚动 Laplace 因子**（失效间隔数据，Kanoun–Laprie 形式）。设间隔为 θ₁…θₙ，对 k = 2…n：

   $$u(k)=\frac{\dfrac{1}{k-1}\sum_{i=1}^{k-1}\sum_{j=1}^{i}\theta_j-\dfrac{1}{2}\sum_{j=1}^{k}\theta_j}{\sum_{j=1}^{k}\theta_j\sqrt{\dfrac{1}{12(k-1)}}}$$

   u < 0 表示可靠性增长（失效强度递减），u > 0 表示可靠性下降。

2. **分组数据的 Laplace 因子**。设第 i 个区间的失效数为 n(i)，对 k = 2…K：

   $$u(k)=\frac{\sum_{i=1}^{k}(i-1)\,n(i)-\dfrac{k-1}{2}\sum_{i=1}^{k}n(i)}{\sqrt{\dfrac{k^2-1}{12}\sum_{i=1}^{k}n(i)}}$$

3. **算术平均检验**：τ(k) = (1/k)·Σᵢ₌₁ᵏ θᵢ；τ(k) 递增表示可靠性增长。

4. **趋势分类** `classify_trend(u_series, alpha=0.05) -> TrendVerdict`，返回类别和**判断理由**：
   - `GROWTH`：末段 u(k) < −z(α) 且整体呈下降；
   - `S_SHAPED`：前段曾出现 u(k) > +z(α)（或明显的正峰），之后下降到负值；
   - `DECAY`：末段 u(k) > +z(α)；
   - `STABLE`：其余情况。
   阈值和"前段""末段"的划分作为参数，并写入 docstring。**这是启发式规则，docstring 中必须注明。**
   附带 `recommended_families`：`GROWTH` → GO、MO、JM；`S_SHAPED` → ISS；`STABLE` → 齐次泊松过程 / 时间序列；`DECAY` → 提示数据可能不处于可靠性增长阶段。

5. **EDA 摘要** `summarize(data) -> EdaReport`：样本量、单位、删失情况、间隔的均值 / 中位数 / 变异系数、异常标记数、趋势结论。

6. **图**（`reliabilitylab/viz/eda_plots.py`，matplotlib，中文字体自动回退：Microsoft YaHei → SimHei → Noto Sans CJK）：
   - 累计失效数 vs 时间（阶梯图）；
   - 失效间隔 vs 失效序号；
   - 滚动 Laplace 因子 + ±1.96 参考线；
   - 算术平均 τ(k)。

7. **命令行**（typer）：
   - `rlab data list`：列出所有数据集
   - `rlab data inspect sys1 [--out reports/]`：打印 EDA 摘要，保存四张图
   - `rlab data screen [--out docs/research/screening.csv]`：对全部数据集跑趋势检验，输出汇总表（名称、口径、n、末段 u 值、最大 u 值、趋势类别、推荐模型族）

### 验收条件

- [ ] 用一组程序生成的、强度严格递减的 NHPP 仿真数据（固定种子），`classify_trend` 输出 `GROWTH`
- [ ] 用齐次泊松过程仿真数据（固定种子，重复 200 次），`STABLE` 的比例 ≥ 85%
- [ ] Laplace 因子的实现与**手算的 3 点小例子**一致（在测试中写出手算过程）
- [ ] `rlab data inspect sys1` 能在全新的虚拟环境中运行，生成 4 张图，中文无乱码
- [ ] `rlab data screen` 生成汇总表。**请把这张表贴在 PR 描述里**，Claude 会据此确定对照数据集 C2

---

## 本周不要做的事

- 不要开始写任何可靠性模型（第 2 周）。
- 不要写数据库和 API（第 3 周）。
- 不要对数据做插值、平滑或删除异常值。
