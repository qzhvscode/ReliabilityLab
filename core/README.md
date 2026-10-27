# reliabilitylab（计算核心）

ReliabilityLab 的 Python 计算包，不依赖数据库和 Web。

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows；Linux/macOS 用 source .venv/bin/activate
pip install -e "core[dev,data]"
pytest core
lint-imports --config core/pyproject.toml
rlab version
```

分层说明见仓库根目录 `AGENTS.md` 和 `docs/adr/ADR-003-五层架构与依赖方向.md`。

## 数据层（T1.1）

`reliabilitylab.data` 提供事件与分组数据的不可变契约，以及失效间隔、时刻、分组计数和累计计数的转换。观测截止时间保留右删失信息；事件时刻单调不减，零间隔保留并在 `EventData.log` 记录 1 起始位置及警告。分箱边界非负，首区间为 `[left, right]`，后续为 `(left, right]`。四个 `from_*` 函数必须显式提供 `unit`，可传入已有 `log` 以延续记录。分组数据不能反推事件时刻。

`load_table(path, kind=None, column=None)` 读取带表头的 CSV / XLSX，返回 `LoadedTable`（原始列、口径建议、置信度、理由及日志）。多列文件需明确指定列；缺失或非数值报错，不删除数据。自动识别只能提供建议，低置信度时应让使用者确认，特别是单调递增的整数可能对应多种口径。分组或累计计数需由调用者另外提供对应边界或时刻，再调用转换函数。

`flag_outliers` 只返回标记，不修改数据。`PreprocessLog.record` 可记录读取、口径、单位换算和异常标记等操作，并通过 `to_json` 导出。XLSX 依赖 `openpyxl`，已声明在包依赖中。

## 数据集探索与趋势筛选（T1.3）

```bash
rlab data list
rlab data inspect sys1 --out reports/sys1
rlab data screen --out docs/research/screening.csv
```

检视输出摘要和四张图；对分组数据只展示分组计数，不反推失效间隔，相关均值和间隔精度留空。需要系统安装 Microsoft YaHei、SimHei 或 Noto Sans CJK 中文字体；缺失时显式报错。

Laplace 两种统计按任务卡公式计算；间隔版使用失效时刻和末次失效时刻，不将右删失尾段加入统计，零时间或零计数的前缀记为未定义。趋势分类为启发式：双侧 5% 正态阈值，仅对 k ≥ 10 寻找最大峰，峰后至少 10 个间隔或分组的独立 Laplace 末值小于负阈值时判为 S 型；否则依据完整序列的末值判定增长、退化或稳定。未满足分类条件的 STABLE 仅表示未满足规则，不能证明无趋势。

筛选表的 `末段u` 是最后一个点的值，`最大u` 是所有有定义值的最大值，`峰值位置k` 是 k ≥ 10 的峰位置，`峰后u` 是峰后观测段单独计算的统计值（不适用时留空）；`记录精度` 是原始间隔中数值可被 60 整除的比例（包括零间隔），不是对记录时间分辨率的确定结论。分组数据不提供该比例。CPU 秒是量级推断，原始出处待核实。筛选结果供人工复核，不应视为最终数据集选择。
