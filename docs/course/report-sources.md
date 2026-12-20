# T8.1 数字来源与复现记录

计算基线为 main 的 `8685e77`，包含 T7.6–T7.17。正文中的实验数值已在该版本实跑复核。下表用文件名、行键及列名定位到每个数值。显示位数以正文为准，CSV 保留原精度。模型名、数据集名及 H 系列编号是标识符，教材和课件的页码、表号、式号按原编号引用。

## 复现实验

从仓库根目录运行下列 PowerShell 命令。按项目 README 安装依赖后，将 `$py` 指向当前可用的 Python。`$out` 可换成任意独立输出目录。正式评测的训练划分、重拟合频率、模型范围与结论卡参数都在命令中给出。

```powershell
$env:PYTHONPATH = "$PWD\core\src;$PWD\api"
$env:PYTHONIOENCODING = "utf-8"
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
$py = (Resolve-Path ".\.venv\Scripts\python.exe").Path
$out = Join-Path $PWD "reports\t81"
New-Item -ItemType Directory -Force $out | Out-Null
git rev-parse --short HEAD > "$out\revision.txt"

function Save-Rlab($Name, $CliArgs) {
    & $py -m reliabilitylab.cli @CliArgs > "$out\$Name.txt"
    if ($LASTEXITCODE -ne 0) { throw "$Name failed" }
}

& $py docs/research/scripts/textbook_ntds_check.py > "$out\ntds-independent.txt"
if ($LASTEXITCODE -ne 0) { throw "textbook_ntds_check failed" }
Save-Rlab 'ntds-textbook' @('board','textbook')
Save-Rlab 'ntds-holdout' @('board','course','ntds','--n-train','26','--n-test','5','--mode','conditional','--models','jm,go,mo','--out',"$out\ntds-holdout")
Save-Rlab 'sys1-eda' @('data','inspect','sys1','--out',"$out\sys1-eda")
Save-Rlab 'screen' @('data','screen','--out',"$out\screen.csv")
Save-Rlab 'sys1-rolling' @('board','rolling','sys1','--start','68','--refit-every','1','--tune','--out',"$out\sys1-rolling")
Save-Rlab 'sys1-diagnosis' @('diagnose','sys1','--start','68','--models','jm,go,mo,iss','--ref','go','--out',"$out\sys1-diagnosis")
Save-Rlab 'sys1-recommend' @('recommend','sys1')
Save-Rlab 'tohma-recommend' @('recommend','tohma')
Save-Rlab 'ntds-audit' @('audit','leakage','ntds','--n-train','26','--n-test','5','--tail','4','--models','jm,go,mo')
Save-Rlab 'sys1-conclude' @('conclude','sys1','--model','go','--mission','1000','--target-reliability','0.9','--bootstrap','200','--seed','0')
Save-Rlab 'sys1g-go' @('fit','sys1g','--model','go')
rg -n '>= 0.5|^TIE =|^BUDGET_SECONDS' core/src/reliabilitylab/validation/rolling.py core/src/reliabilitylab/decision/insights.py core/tests/integration/test_report_slow.py > "$out\protocol-constants.txt"
```

## 实验数字索引

| 报告位置 | 数字或结论 | 生成命令和输出定位 |
| --- | --- | --- |
| 评测方法 · 评分点 | 覆盖率低于 50% 的模型从可比层排除，相对差 0.1% 内按并列解释 | `protocol-constants.txt` 中的 `coverage[name] >= 0.5` 与 `TIE = 1e-3`。并列取同指标两值的差除以二者中的较小值，使用未四舍五入的数值。 |
| NTDS 教材校准 · 数据与 GO 参数 | 第 28 个间隔取 47。前 26 点 GO 参数为 33.9935、0.00579 | `textbook_ntds_check.py` → `ntds-independent.txt` 的首行、`文献47` 实测行及 `GO 时间域 前26个` 行。相同文件的 `JM n=26` 和教材核对报告解释 E3。 |
| NTDS 教材校准 · JM 列 | 第 27–31 项及 28.44、34.87、45.05、63.63、108.29。样本内用 31 点拟合 | `board textbook` → `ntds-textbook.txt` 首段 `index,computed,textbook,difference` 的 `computed` 列及 `leakage=True` 注记。独立脚本的 `JM(n=31)` 行给出同一组值。 |
| NTDS 教材校准 · 两列 GM | 每行序号及两个五项向量。窗口分别为 7 和 9 | `board textbook` → `ntds-textbook.txt` 各 `GM11 m=` 块的 `index`、`computed` 和 `textbook` 列。每块首行解释 `textbook_mixed`。另有 `actual_based` 可核对间隔定义。 |
| NTDS 教材校准 · AE 与列来源 | 第 27–30 项。GM7、GM9、JM、GO、MO 的 AE 分别为 1.3388、1.7880、2.4388、1.4796、2.2632 | `textbook_ntds_check.py` → `ntds-independent.txt` 的 `AE 变体` 节，五行的 `前4个` 字段和 `文献47` 实测行。`GO n=31` 下的 `1/λ(t_{i-1})` 行与 `书 MO` 相同。预测列的完整复现状态见[教材核对](../research/textbook-verification.md#5-表-64-核对p106最关键)。 |
| NTDS 正式留出 · 切分与精度表 | 训练 26、测试 5，JM、MO、GO 各自的五项指标 | `board course` → `ntds-holdout/metrics.csv`，按 `model` 取 `mae,ae,mspe,rmse,r2`。`n_total` 和 `n_used` 均为 5，`basis=conditional_median`。`predictions.csv` 用 `index,status` 验证三者逐点覆盖相同。 |
| sys1 滚动 · 实验范围及缺失 | 起点 68、每步重拟合、两层各 68 共同点。相对误差各排除 1 个零值点，ISS 边界估计 68 次 | `board rolling` → `sys1-rolling.txt` 的 `共同评分点数`。`rolling_predictions.csv` 的 `index,actual,refitted,fit_status,reason`。两层 CSV 的 `n_ae_undefined`、ISS 行的 `n_boundary`。`rolling_excluded.csv` 无数据行。 |
| sys1 滚动 · 排名和指标表 | 表内各非并列名次及所有指标。GO 与 ISS 的 MAE、RMSE 均按并列解释 | `board rolling` → `sys1-rolling/rolling_common.csv` 和 `rolling_comparable.csv`，逐 `model` 取 `rank,mae,ae,mspe,rmse,r2`。两表数值一致。GO、ISS 的原始 MAE、RMSE 相对差均小于上文阈值。 |
| sys1 滚动 · 预测分布 | PLR +6.5199，68 个成对密度点 | `diagnose` → `sys1-diagnosis.txt` 的 `MO,GO` 终值行。MO、GO 的 `loglik_steps` 都等于整个窗口的 68。诊断仅用指定的经典模型，命令单独运行。 |
| tohma 的 S 型对照 | 111 组、峰值位置 14、峰值 9.1764、峰后 97 组及 u 值 −15.8750。AIC 641.8545、723.7555。sys1 末值 −9.1067 | `recommend` → `tohma-recommend.txt` 的观测数、Laplace 发现行、`ISS,ok` 和 `GO,ok` 行。`sys1-recommend.txt` 的 Laplace 发现行。筛选 CSV 的分组 `n` 是失效次数合计，趋势的观测数使用推荐输出的组数。 |
| 泄漏审计 | 训练 26、测试 5、验证尾段 4。PLR 权重下 A/B/C 的 MAE 为 42.17、42.64、45.24，JM 为 39.70 | `audit leakage` → `ntds-audit.txt` 的首行、`JM` 单模型行（`mae,n_used,coverage`）和组合表 `A,plr`、`B,plr`、`C,plr` 的 `mae` 列。此处 JM 及三个组合在同一测试窗口计分。 |
| 可靠性结论卡 · 设置 | 任务时长 1000，目标 0.9，bootstrap 200 次、种子 0、失败 0 | `conclude` → `sys1-conclude.txt` 的任务配置行。 |
| 可靠性结论卡 · 估计量表 | 四行的点估计和两组区间全部字段 | 同一输出以 `remaining_failures`、`current_intensity`、`mission_reliability`、`time_to_target_reliability` 为行键，从 `value,delta_low,delta_high,bootstrap_low,bootstrap_high` 五列读数。 |
| 失败与局限 | sys1g 上 $`b\to0`$ 的极限、参数为空及状态 | `fit sys1g --model go` → `sys1g-go.txt` 的唯一结果行，含 `status=not_identifiable`、`params={}` 和警告。 |
| 测试与质量保证 | 基线 CI core 406、API 137、Web 44、E2E 14 项通过 | 下节列出命令和文件位置。 |

## 教材式号与固定引用

教材引用号与模型规格相互核对，统计口径以代码和实际运行输出为准。原教材图片及教学课件由课程资料提供，未提交到仓库。

| 报告位置 | 固定编号或数学常数 | 核对位置 |
| --- | --- | --- |
| 课题与目标、参考资料 | 课件 2026 版的 P13、P69、P74 | `课程设计/软件可靠性分析课程设计教学课件2026.pptx` 的页脚及正文。对应 PPTX 内部 `ppt/slides/slide11.xml`、`slide63.xml`、`slide68.xml`。本次提取文本为 `course-slides.txt`。 |
| 系统设计、数据口径 | ADR-003、ADR-004 编号 | 对应 [分层决策](../adr/ADR-003-五层架构与依赖方向.md)、[相同失效时刻决策](../adr/ADR-004-零失效间隔与相同失效时刻.md)。 |
| 模型原理、伪代码 | JM 式 5.1–5.8、GO 式 5.11–5.19、MO 式 5.20–5.25、ISS p90 与式 5.29、5.30 | [教材索引](../research/textbook-verification.md#1-页码索引)和各模型规格的数学定义与参数估计。$\ln 2$ 由中位数定义得到。GO 的 $nT/2$ 检查见 `models/go.py` 的事件似然剖面。GM 的相邻均值、响应式和列常数见 `models/gm11.py` 的 `fit_window`。路径相对 `core/src/reliabilitylab`。 |
| 模型原理 | ARIMA 式 6.7–6.16、BP 式 6.28–6.35 与 6.54–6.55、SVR 式 6.40–6.52 与 6.54–6.57、GM 式 6.17–6.24 与 6.27 | 同上，分别核对教材索引的模型条目与链接的模型规格。适应度式 6.54–6.55 在 BP、SVR 规格的寻优小节有引文。 |
| 指标定义、教材校准 | 式 6.1–6.5、决定系数中的 1 和平方、教材表 5.1、5.2、6.4 与勘误 E1–E6 | [原式及校准记录](../research/textbook-verification.md)。实现见 `core/src/reliabilitylab/validation/metrics.py`。本次输出 `ntds-independent.txt` 与 `ntds-textbook.txt` 复核各勘误。 |

## 测试计数与环境

复用上面的 `$py`、`$out` 和环境变量。本机 Web 命令使用同一源码版本下已安装依赖的 `web/`。本机要执行 MySQL 用例时，应按 README 指定独立空测试库。端到端测试需占用演示端口，运行前先关闭演示。正文使用同一计算基线的 CI 实跑计数，CI 配有 MySQL 8。

```powershell
& $py -m pytest core -q --basetemp "$out\tmp-core" > "$out\pytest-core.txt"
& $py -m pytest api/tests -q --basetemp "$out\tmp-api" > "$out\pytest-api.txt"
ruff check core api > "$out\ruff.txt"
ruff format --check core api >> "$out\ruff.txt"
lint-imports --config core/pyproject.toml > "$out\lint-imports.txt"
Push-Location web
try {
    npm run lint *> "$out\web-lint.txt"
    npm run typecheck *> "$out\web-typecheck.txt"
    npm test *> "$out\web-test.txt"
    npm run build *> "$out\web-build.txt"
    $env:RLAB_PYTHON = '..\.venv\Scripts\python.exe'
    npm run e2e *> "$out\web-e2e.txt"
} finally {
    Pop-Location
}
gh run view 46564393582 --log |
    ForEach-Object { $_ -replace '\x1b\[[0-9;]*m', '' } |
    Select-String '406 passed|137 passed|44 passed|14 passed' |
    ForEach-Object Line > "$out\ci-summary.txt"
```

- `ci-summary.txt` 按任务查找 `core`、`api`、`web` 和 `e2e`，计数依次是 406、137、44、14。E2E 启动真实 API 和前端。[基线 CI](https://github.com/qzhvscode/ReliabilityLab/actions/runs/46564393582)
- 若要单独复核报告 H1–H5 所述的测试路径，在 `core/tests` 查找 `test_rolling_no_leakage_and_refit`、`test_drift_is_detected_by_the_y_plot`、`test_card_reports_the_unreachable_share`、`test_leaky_weights_ignore_training_and_honest_weights_ignore_test`。完整报告和 CSV 对照见 `integration/test_report_run.py`。


## 全量数字核对

先完成上面的实验与 CI 取证，再执行以下命令。原始文本输出仍保留，核对脚本把其中的数字映射到原文件和行号，并使用全部 CSV 和 JSON 结果对十份文档逐份运行 `rlab check-numbers`。结果和人工复核说明见[数字核对记录](number-audit.md)。

```powershell
Save-Rlab 'sys1-iss' @('fit','sys1','--model','iss')
Save-Rlab 'sys1g-recommend' @('recommend','sys1g')
$history = foreach ($run in 40979651485,41765544251,43433240434) {
    gh run view $run --log |
        ForEach-Object { $_ -replace '\x1b\[[0-9;]*m', '' } |
        Select-String '52 passed|98 passed|171 passed|19 passed' |
        ForEach-Object Line
}
$history | Set-Content "$out\historical-ci.txt" -Encoding utf8
& $py docs/course/scripts/audit_numbers.py "$out" "$out-audit"
```

模板格式由课程提供，本阶段核对的是仓库内 Markdown 定稿。


## T8.3 提交包新增图表与算法文档实测数据

- 从仓库根目录运行 python scripts/generate-submission-evidence.py。脚本调用 rlab data inspect 分别处理 sys1、tohma 和 ntds，原始图位于 artifacts/submission/evidence/<dataset>-eda/，使用完整观测作探索性分析。
- rlab run --dataset sys1 --models all --start 68 --tune --bundle-ready --out artifacts/submission/evidence/sys1 产生 HTML、figures、metrics_rolling_strict.csv、metrics_rolling_comparable.csv 及 replay/expected.json。单模型与组合模型图来自后者的逐点真值、预测值、状态；表内八个单模型指标来自同一严格评分窗。
- 单模型文档的完整数据默认配置参数用 rlab fit sys1 --model jm/go/mo/iss/gm11/arima/bp/svr 分别重跑；指标表为滚动结果，完整数据参数为探索性拟合，两种用途明确区分。
- Web 截图由 node web/submission-screenshots.mjs 实际访问本地服务，并请求 NTDS（JM、GO、MO；训练 26，留出 5）。图像及耗时记录位于 artifacts/submission/evidence/web/。

## 结果分析中新增数字的来源

报告第 7 节和九份算法文档第 8 节的误差分析由 `scripts/analyze-submission.py` 计算，输出为 `artifacts/submission/evidence/analysis.txt`。脚本只读取 `sys1/replay/expected.json` 的逐点实测值与预测值，不改变任何预测。

| 文档中的数字 | 定位 |
| --- | --- |
| 误差中位数、平均偏差、偏长点数、预测范围、负预测数、最大三点占比 | 每个模型的前五行；与 `sys1/model_error_details.csv` 相互核对 |
| 误差最大的点 | 每个模型的 `worst` 行 |
| u-plot 的 KS 距离与 p 值 | `u-plot` 行；对数预测密度之和由同一文件的 `logpdf` 求和 |
| 组合权重的变化 | ENS 各行的 `weights #74、#95、#136`；第 94、100 步取自 `expected.json` 的 `weights` |
| BP、SVR 选中的超参数与适应度，ARIMA 阶数 | `BP best`、`SVR best`、`ARIMA order` 行 |
| 前 68 次与前 135 次拟合的参数 | `jm/go/mo first 68`、`first 135` 行 |
| BP 第 136 点的 10 个随机种子 | `BP #136 seed=` 行 |
| 参数固定的留出结果 | `sys1/metrics_holdout.csv` |
| sys1 上三种权重来源的 MAE | `sys1/leakage_audit.csv`，训练 102、测试 34 |
| 残差均值、偏度、Ljung–Box p 值、游程 Z 值 | `sys1/residual_tests.csv` |
| 公式右侧的教材式号 | 逐条对照教材原页照片 p84–91、p98–119；见 `docs/research/textbook-verification.md` |
| 前后各 68 个间隔的平均值、零间隔个数、尾段 2526 | 数据集 `sys1` 的间隔序列与截止时刻直接计算 |

报告中的章节名已随本次改写调整，上文各表的“报告位置”按内容对应。
