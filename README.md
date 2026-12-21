# ReliabilityLab

> 一个能回答"这款软件现在有多可靠、还要测多久"的可信软件可靠性分析工作台。

南京航空航天大学《软件可靠性分析》课程设计（2026）。系统从真实软件失效数据出发，完成
**数据分析 → 模型选择 → 参数估计 → 预测验证 → 可靠性结论** 的完整流程。

## 系统要回答的三个问题

1. **残留错误还有多少？**
2. **下一时刻的失效率是多少？**
3. **当前可靠度能否达标？还需要测试多久？**

## 功能规划

| 类别 | 内容 |
|---|---|
| 模型（8 个） | 经典：JM、GO、MO、Inflection S-shaped；人工智能：BP 神经网络、SVR；时间序列：ARIMA、GM(1,1) |
| 精度指标 | MAE、AE、MSPE、RMSE、R² |
| 评测方式 | 滚动起点一步预测（主榜）；留出多步预测（课件方式） |
| 亮点 | 趋势检验驱动的模型推荐；u-plot / y-plot / 序贯似然比预测质量诊断；带置信区间的可靠性结论卡；组合模型数据泄漏审计 |
| 数据 | Musa 收集的 16 个真实系统失效数据（经 Rsrat 包，MIT 许可）、Tohma 数据、教材 NTDS 算例 |

## 当前进度

见 [`docs/progress/`](docs/progress/) 中的每周记录和 [Milestones](../../milestones)。

| 版本 | 目标 | 状态 |
|---|---|---|
| v0.1.0 | 数据层与趋势检验 | 已发布 |
| v0.2.0 | 经典模型 JM / GO / MO 与教材校准 | 已发布 |
| v0.3.0 | 8 个模型全部接入，滚动回测 | 已发布 |
| v0.4.0 | **课程基础版**：组合模型、泄漏审计、四类图、一键报告；软件部分的课程要求达成（对照见 [docs/course/requirements-checklist.md](docs/course/requirements-checklist.md)） | 已发布 |
| v0.5.0 | 有依据的模型推荐（H2）、预测质量诊断（H3：u-plot / y-plot / 序贯似然比）、似然曲面与剖面区间；Web 工作台数据页与建模页（可上传数据） | 已发布 |
| v0.6.0 | 可靠性结论卡（H4：剩余错误数、当前强度、R(Δ\|T)、还需测试时间，delta 与 bootstrap 区间）；Web 对比页、诊断页、结论卡页 | 已发布 |
| v0.9.0 | 完整产品：一键启动、三问首页、自定义模型与模型推荐、泄漏审计、横向评测、模拟实验、可复现包；课程报告初稿 | 已发布 |
| v1.0.0 | 答辩版：课程报告与算法设计文档定稿、演示讲稿、提交包 | 已发布 |

变更清单见 [发布说明](CHANGELOG.md)。发布前验证见 [安装、离线与测试记录](docs/course/release-verification.md)。

## 一键启动演示

首次运行时，在仓库根目录用 Python 3.12 创建虚拟环境并安装依赖。前端需要 Node.js 22。

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e "core[dev,data]" -e "api[dev]"
npm --prefix web ci
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-demo.ps1        # 启动并打开浏览器
powershell -ExecutionPolicy Bypass -File scripts\start-demo.ps1 -Stop  # 停止
```

启动器默认使用独立的 SQLite 演示库 `artifacts/demo.db`，并预置 sys1 的滚动与留出实验、NTDS 前 26 个间隔的数据集。加 `-UseEnv` 时改用 `api/.env` 中配置的数据库。依赖安装完成后可以离线启动，DeepSeek 相关功能需单独配置且依赖网络。

导航中的“介绍”是滚动式 3D 介绍页（`/intro.html`），源码和打包方法见 [web/intro](web/intro/README.md)。它使用 Three.js（MIT），标题字形取自 Noto Serif SC（SIL Open Font License 1.1）。从介绍页进入工作台时的过渡动画用单线连笔字体 EMS Allure 的笔画骨架书写（SIL Open Font License 1.1），独立演示和生成脚本见 [prototypes/splash](prototypes/splash/README.md)。

## 架构

```text
web/   React + TypeScript + ECharts      （第 5 周起）
  │  REST
api/   FastAPI + SQLAlchemy + MySQL 8    （第 3 周起）
  │
core/  reliabilitylab 计算核心（课件五层架构）
       ├─ 展示层/编排  cli · experiment · report · viz
       ├─ 验证层       validation · ensemble · decision
       ├─ 算法层       solvers
       ├─ 模型层       models
       └─ 数据层       data
```

核心包不依赖数据库和 Web，可以单独通过命令行使用。

## 快速开始

```bash
git clone https://github.com/qzhvscode/ReliabilityLab.git
cd ReliabilityLab
python -m venv .venv
.venv\Scripts\activate
pip install -e "core[dev,data]"
pytest core
rlab version
```

## 本机 MySQL 初始化

本项目使用 MySQL 8；在授权的 MySQL 管理会话中创建数据库及专用账号（请使用自己的密码）：

```sql
CREATE DATABASE reliabilitylab CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'rlab'@'127.0.0.1' IDENTIFIED BY '请替换为实际密码';
GRANT ALL PRIVILEGES ON reliabilitylab.* TO 'rlab'@'127.0.0.1';
```

本机服务为 `MySQL80`。在仓库根目录安装两个本地包后进入 `api`，复制 `.env.example` 到 `.env` 并填写账号密码；`.env` 不提交。密码含 URL 特殊字符时需进行百分号编码。

```powershell
pip install -e "core[dev,data]" -e "api[dev]"
cd api
Copy-Item .env.example .env
# 编辑 .env，填写 DATABASE_URL
alembic upgrade head
python -m reliabilitylab_api.import_data
```

重复导入不会重复创建观测；CSV 的 SHA-256 变化时更新观测，元数据单独变更时只刷新元数据。SQLite 仅供测试。

Windows（PowerShell）下运行本机 MySQL 集成测试（D4）时，用 `$env:` 设置 `RLAB_MYSQL_URL`，指向**专用空测试库**；未配置则跳过 MySQL 测试。测试会执行迁移和回滚，**不要指向正式库**，也不要把该变量写进 `.env`：

```powershell
# 在仓库根目录执行（若仍停留在 api/ 目录，先 cd ..）
$env:RLAB_MYSQL_URL = "mysql+pymysql://rlab:请替换为实际密码@127.0.0.1:3306/rlab_test?charset=utf8mb4"
pytest api/tests -m slow -v
Remove-Item Env:RLAB_MYSQL_URL   # 测试结束后清除
```

Bash 下对应写法为 `export RLAB_MYSQL_URL="mysql+pymysql://..."`；CI 中的 MySQL 8 服务容器同样通过该变量提供连接串。

## FastAPI 服务

`api/` 通过 REST 暴露数据集、模型与实验，默认允许前端 `http://localhost:5173` 跨域。安装两个本地包并完成上一节的 `.env` 与迁移后，在仓库根目录启动：

```powershell
pip install -e "core[dev,data]" -e "api[dev]"
uvicorn reliabilitylab_api.main:app --reload
```

浏览器打开 <http://127.0.0.1:8000/docs> 可查看当前接口契约，包括数据、模型、实验、诊断、结论、导出与批注。实验支持同步调用和后台任务，计算结果写入所配置的数据库。

### 对比页、诊断页与结论卡

| 方法与路径 | 返回 | 说明 |
|---|---|---|
| `GET /experiments/{id}/comparison` | `Comparison` | all / common / comparable 三种口径的名次与指标、共同点上的累计绝对误差、覆盖不足清单、残差检验；`all` 口径没有共同横轴，`indices` 与 `cumulative_abs_error` 为空 |
| `GET /experiments/{id}/prequential?reference=GO` | `Prequential` | u-plot、y-plot、PLR；holdout 返回 422 `not_rolling`，迁移前的旧实验返回 409 `prequential_unavailable` |
| `GET /datasets/{name}/profile?model=go\|jm` | `Profile` | 剖面似然、Wald 对照与 GO 曲面；上限不存在时为 `null` 并附原因 |
| `GET /datasets/{name}/conclusion?model=go&mission=7` | `Conclusion` | H4 结论卡；复用 `reliabilitylab.decision.conclusion`，B 上限 1000 |

滚动实验在 `POST /experiments` 时自动记录 `u` 与 `logpdf`（迁移 `0003_prequential`），旧实验需要重新运行才有诊断数据。

### 上传数据集

```bash
curl -X POST http://127.0.0.1:8000/datasets \
  -F "file=@intervals.csv;type=text/csv" \
  -F "name=field_a" \
  -F "data_kind=interfailure_times" \
  -F "unit=hours"
```

CSV 为单列 UTF-8：首行不是数字时视为表头。`data_kind` 取三种之一：

| data_kind | 每行含义 | 备注 |
|---|---|---|
| `interfailure_times` | 一个失效间隔 | 最常用 |
| `failure_times` | 累计失效时刻 | 可加 `end_time` 表示右删失 |
| `grouped_counts` | 一个分组内的失效数 | 各组时长相等，按 1 个单位处理 |

约束：文件 ≤ 1 MB、≤ 10000 行；`name` 须匹配 `^[a-z0-9_-]{1,40}$`；重名返回 409；校验失败返回 422。失败响应统一为：

```json
{"error": {"code": "invalid_number", "message": "文件中有无法解析为数字的值",
           "field": "file", "detail": "values must be numeric: ..."}}
```

`code` 用于前端分支，`message` 可直接展示。上传的数据集与内置数据集一样出现在 `GET /datasets`（`source = "upload"`），可直接用于 `POST /experiments`。实验详情里的 `curve` 是**该次运行所用拟合**的均值函数（留出用训练段、滚动用最后一次重拟合），时间轴与观测同单位同原点；没有解析均值函数的模型返回 `null` 并在 `curve_note` 说明。

接口契约由代码生成，修改路由或模型后重新生成并提交：

```powershell
python -m reliabilitylab_api.openapi_export
pytest api/tests
```

`api/tests` 会断言 `docs/api/openapi.yaml` 与代码生成的 schema 完全一致；NaN 与 inf 在 JSON 中统一为 `null`，原始 `status` 保留。

## 一键生成报告

一条命令跑完数据摘要、趋势检验、模型拟合、留出评测、H1 滚动评测、四种组合、泄漏审计、残差检验与绘图，输出单文件 HTML（图片以 base64 内嵌，可离线打开或打印成 PDF）：

```bash
rlab run --dataset ntds                    # 默认全部模型，输出 reports/ntds/report.html
rlab run --dataset sys1 --tune             # BP/SVR 做训练段内的超参数搜索
rlab run --dataset sys1 --n-train 100 --n-test 36 --start 68
```

默认留出取前 75% 作训练，滚动起点 `n₀ = max(⌈n/2⌉, 20)`。输出目录含 `report.html`、`figures/`、三张指标 CSV（留出、严格层、可比层）与 `leakage_audit.csv`。分组数据（如 tohma）只做趋势检验与 GO/ISS 拟合，报告中写明“分组数据不做间隔预测评测”。

`--save` 在配置了 `DATABASE_URL` 时写入数据库；未配置或未安装 `api` 时只提示并跳过，不中断运行。示例报告见 `docs/examples/`。

## 仓库结构

```text
core/       Python 计算核心与测试
api/        FastAPI 后端（第 3 周起）
web/        React 前端（第 5 周起）
datasets/   数据提取脚本与处理后的数据（含来源与许可说明）
docs/
  model-spec/ 模型规格（公式、假设、求解、测试）
  research/   数据集筛选等调研
  progress/   每周进度记录
  course/     算法设计文档、课程设计报告
```

## 数据来源与引用

- Musa, J. D. (1979). *Software Reliability Data*. Bell Telephone Laboratories；经 Data & Analysis Center for Software (DACS) 发布。
- Okamura, H. *Rsrat: A Software Reliability Assessment Tool with NHPP-Based Models* (v1.6.4). https://github.com/SwReliab/Rsrat （MIT License）
- 张德平.《软件系统可靠性分析基础与实践》. 清华大学出版社, 2025.

详见 [`datasets/README.md`](datasets/README.md)。
