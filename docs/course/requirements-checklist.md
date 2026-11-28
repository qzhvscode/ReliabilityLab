# 课程要求对照（W7，main b1332c2）

最新发布标签为 `v0.6.0`，当前里程碑目标为 `v0.9.0`。

对照依据：《软件可靠性分析课程设计教学课件 2026》P61–P69，以 P69“模块四实验任务与提交要求”为主。

## 1. 实验任务（P69）

| 要求 | 状态 | 对应实现 |
|---|---|---|
| 按五层架构实现至少 5 个可靠性模型 | 达成 | 8 个模型：JM、GO、MO、ISS、GM(1,1)、ARIMA、BP、SVR；五层由 import-linter 在 CI 中强制，见 `docs/adr/` |
| 统一接口设计与五项精度指标计算 | 达成 | `models/base.py` 的 `ReliabilityModel`；MAE、AE、MSPE、RMSE、R² 见 `validation/metrics.py` |
| 至少两类可视化图表（拟合 / 对比） | 达成 | 四类（P61）：累计失效拟合、失效间隔预测对比、多模型精度柱状图、残差分布图 |
| 用教材标准算例校准模型输出 | 达成 | `core/tests/golden/`：NTDS 经典模型、ISS、GM(1,1) 表 6.3 与 6.4；勘误 E1–E6、C1–C2 见 `docs/research/textbook-verification.md` |

## 2. 其他页的要求

| 页 | 要求 | 状态 | 说明 |
|---|---|---|---|
| P61 | 中文字体、x 轴为失效序号 | 达成 | 累计失效图的 x 轴为时间，这是累计失效曲线的常规画法 |
| P61 | 实测用实线、预测用虚线；图例标注模型名与 RMSE | 达成 | 第 5 周统一（T5.2）：累计失效拟合图、留出对比图、滚动一步预测图中，实测均为实线，模型曲线均为虚线，图例写“模型名 RMSE=…”；Web 建模页遵循同样的约定 |
| P62 | 四种权重方法，权重随时间动态调整 | 达成 | `ensemble/`，第 i 步只用之前的信息；泄漏审计见 `docs/research/leakage-audit.md` |
| P63 | 主流程编排；单模型失败不影响其他模型，原因有记录 | 达成 | `rlab run` 一键流程；失败以 `FitStatus` / `PredStatus` 和原因写入结果与 CSV |
| P64 | 按模块分目录、文档字符串、类型注解、数据路径不硬编码 | 达成 | 分层由 import-linter、代码风格由 ruff 在 CI 中检查；公共接口有文档字符串和类型注解（靠评审保证，没有工具强制）；数据集经 `datasets/` 注册表加载 |
| P65 | 单元测试（指数 MLE、GM(1,1) 参数、矩阵求解）与集成测试 | 达成 | 指数 MLE 见 `test_model_base_solver.py`；GM(1,1) 的 a、b（最小二乘解）见 `golden/test_gm11_textbook.py`；在 `b1332c2` 本地运行 `pytest core --collect-only -q` 和 `pytest api/tests --collect-only -q`，分别收集 core 360 项（含慢测试）和 API 75 项（含需连接 MySQL 的用例）。`npm test` 实际通过 36 项 |
| P67 | 多个性能指标对比并说明结论 | 达成 | HTML 报告的留出评测、H1 滚动评测（严格层、可比层两层排名）、组合模型各节；另有 H3 预测质量诊断（u-plot、y-plot、序贯似然比） |
| P67 | 模型选择是否有依据 | 达成 | H2 四步推理链（趋势、算术平均印证、数据条件、拟合检查），见报告第 2 节、Web 数据页的推荐面板与 `docs/model-spec/RECOMMEND.md`；评测流程中只用训练段 |
| 课件开篇三问 | 当前可靠度能否达标、还需测试多久 | 达成 | H4 可靠性结论卡：剩余错误数、当前强度、R(Δ\|T)、达到目标可靠度或强度还需的测试时间，各附 delta 方法与参数 bootstrap 区间；见 `rlab conclude`、报告中“可靠性结论卡（H4）”一节、Web 结论卡页与 `docs/model-spec/CONCLUSION.md` |

## 3. 提交物（P69、P74）

| 提交物 | 状态 | 计划 |
|---|---|---|
| 可运行系统（现场演示） | 达成：命令行、一键 HTML 报告、Web 工作台（数据、建模、对比、诊断、结论卡五个页面，可上传数据并运行模型） | `rlab run --dataset sys1 --tune`；Web 启动方法见 `web/README.md` |
| 程序源码（含测试） | 达成 | 本仓库 |
| 算法设计文档 | 初稿已合并，待本人审阅 | 第 7 周，`docs/course/algorithm-design.md`（PR #80） |
| 课程设计报告（原理、流程图、伪代码、结果分析） | 初稿待提交 | T7.8，`docs/course/report.md` |

答辩要求（P74）中的“现场跑通系统”“展示精度对比结果”，现在用 `rlab run` 生成的报告或 Web 工作台即可满足；“说明至少两个模型的原理与参数求解”需要结合 `docs/model-spec/` 准备讲稿。
