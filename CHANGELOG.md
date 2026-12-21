# ReliabilityLab 发布说明

## v0.9.0（阶段一至三）

本节以 `v0.6.0` 后合并的提交为范围，包含第七周的工程功能、报告和答辩材料。

| 范围 | 变化 | PR |
|---|---|---|
| 算法设计 | 增加分层设计、模型推导、求解伪代码与验证记录 | [#80](https://github.com/qzhvscode/ReliabilityLab/pull/80) |
| 演示与工作台 | SQLite 一键启动、预置实验、推荐缓存与界面文案 | [#81](https://github.com/qzhvscode/ReliabilityLab/pull/81) |
| 规则解读 | 增加开篇三问与来自计算结果的解读 | [#82](https://github.com/qzhvscode/ReliabilityLab/pull/82) |
| 组合与审计 | 增加泄漏审计、组合结果对比和导出 | [#83](https://github.com/qzhvscode/ReliabilityLab/pull/83) |
| 模型扩展 | 受限公式模型、准入测试和本机插件接口 | [#84](https://github.com/qzhvscode/ReliabilityLab/pull/84) |
| 数据与后台任务 | 上传预览、数据体检、后台运行与取消、前后端端到端测试 | [#85](https://github.com/qzhvscode/ReliabilityLab/pull/85) |
| 任务规划 | 登记第七至八周任务卡 | [#86](https://github.com/qzhvscode/ReliabilityLab/pull/86) |
| 进度记录 | 补齐第 4–7 周过程记录与演示命令 | [#87](https://github.com/qzhvscode/ReliabilityLab/pull/87) |
| 报告性能 | 复用完整报告中的计算中间结果并验证耗时预算 | [#88](https://github.com/qzhvscode/ReliabilityLab/pull/88) |
| 课程报告 | 提交报告初稿、数字来源索引和复现实验命令 | [#89](https://github.com/qzhvscode/ReliabilityLab/pull/89) |
| 求解过程 | 展示经典模型求解轨迹与 GM(1,1) 教材窗口 | [#90](https://github.com/qzhvscode/ReliabilityLab/pull/90) |
| 数字核对 | 按书写精度匹配实验数值，区分弱匹配和未匹配 | [#91](https://github.com/qzhvscode/ReliabilityLab/pull/91) |
| 答辩题库 | 增加问题、答题要点、出处及复现命令 | [#92](https://github.com/qzhvscode/ReliabilityLab/pull/92) |
| 横向评测 | 生成内置事件数据报告，工作台只读展示已保存结果 | [#93](https://github.com/qzhvscode/ReliabilityLab/pull/93) |
| 模拟实验 | 后台生成 NHPP 仿真实验及区间覆盖率结果 | [#94](https://github.com/qzhvscode/ReliabilityLab/pull/94) |
| 可复现包 | 从报告或保存的实验导出 ZIP，校验清单和源数据后重算 | [#95](https://github.com/qzhvscode/ReliabilityLab/pull/95) |
| 批注和讲稿 | 固定图表标识的批注管理，导出系统解读和个人批注 | [#96](https://github.com/qzhvscode/ReliabilityLab/pull/96) |
| 结果解释 | 可选 DeepSeek 解释，显示发送的实验摘要与数字核对结果 | [#97](https://github.com/qzhvscode/ReliabilityLab/pull/97) |
| AI 推荐契约 | 登记 ADR-007 与 T7.17 任务卡 | [#98](https://github.com/qzhvscode/ReliabilityLab/pull/98) |
| 模型推荐 | 提供离线目录与可选 AI 候选。准入、训练内验证、等价标注和并列评分均由本地程序完成 | [#99](https://github.com/qzhvscode/ReliabilityLab/pull/99) |

### 部署与数据

- 全新安装需要获取 Python 和 Node.js 依赖。依赖齐备后，默认 SQLite 演示和本机 MySQL 演示均可离线启动。
- 从 `v0.6.0` 的数据库升级时，先按现有部署流程备份，再运行 `alembic upgrade head`。迁移新增自定义公式、批注和模型来源相关结构，最新版本为 `0006_model_advice`。
- 用户选择 DeepSeek 解释或 AI 候选时需要网络与个人配置。离线仍可运行模型库候选、拟合、评测、诊断与报告。
- 课程数据及其单位、来源与权利说明沿用仓库元数据。

## v1.0.0（答辩版）

包含经阶段四验收的课程报告定稿、算法设计修订、全量数字核对记录和发布前检查。另附完整的演示录屏讲稿。提交包只含课程要求的材料，不含开发过程文件。

## v1.0.1

- 修复数据页的趋势筛选：前端的类别名称与后端不一致，选任何一类都显示 0 个数据集。筛选项现在显示各类数量，并增加连接真实后端的测试。
- 数据列表、横向报告和模型推荐中的趋势类别统一显示为中文。

## v1.0.2

- 数据页可以删除上传的数据集，之后能用同名重新导入。内置数据集不能删除；已有实验使用时需要再次确认，才会连同实验一起删除。
- 增加演示用的外部数据 `docs/examples/tandem_release1.csv` 和对应讲稿。

## v1.0.3

- AI 解释改为聊天窗口，支持示例问题、连续追问和失败重试。追问时会附上此前最多 6 轮问答，数字仍只与计算结果核对。

## v1.0.4

- 修复 AI 解释把 MAE 排名当作 RMSE 排名的问题：按每个指标分别给出排名和并列第一的模型。
- AI 回答先给结论，可以解释概念；看不到实测数据时不判断曲线的贴合程度。系统结论优先于图表数据发送。

## v1.0.5

- 建模页可以直接删除自己添加的模型，已有实验不受影响。内置模型不能删除。
- 自定义模型显示名称、一句话简介和公式。常见模型自动识别，其他公式可以在保存时填写简介。

## v1.0.6

- 增加滚动式 3D 介绍页，从导航的“介绍”进入（`/intro.html`）。用 sys1 的真实失效记录和八模型评测结果讲一遍系统要回答的问题，可离线打开；浏览器不支持 WebGL 时显示图文版。

## v1.0.7

- 从介绍页点“打开工作台”或“进入工作台”后，播放约 5 秒的全屏过渡动画：连笔手写 Welcome ReliabilityLab，勾勒并点亮 Logo，再扩散穿屏露出“三问”页。“三问”页在动画下面提前加载，结束时不闪白。按 Esc、空格或右下角 Skip 可跳过；系统设置了减弱动效时只做 0.5 秒的淡入淡出。
- 导航左上角的 ◆ 换成正式 Logo。
