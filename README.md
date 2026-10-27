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
| v0.1.0 | 数据层与趋势检验 | 进行中 |
| v0.2.0 | 经典模型 JM / GO / MO 与教材校准 | 计划中 |
| v0.3.0 | 8 个模型全部接入，滚动回测 | 计划中 |
| v0.4.0 | **课程基础版**：全部课程要求达成 | 计划中 |
| v0.5.0 – v0.6.0 | 亮点功能与 Web 工作台 | 计划中 |
| v1.0.0 | 答辩版 | 计划中 |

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

## 仓库结构

```text
core/       Python 计算核心与测试
api/        FastAPI 后端（第 3 周起）
web/        React 前端（第 5 周起）
datasets/   数据提取脚本与处理后的数据（含来源与许可说明）
docs/
  rfc/        总体方案
  adr/        架构决策记录
  tasks/      任务卡
  model-spec/ 模型规格（公式、假设、求解、测试）
  research/   数据集筛选等调研
  progress/   每周进度记录
  course/     算法设计文档、课程设计报告
```

## 协作方式

本项目由学生本人主导，借助 AI 辅助开发：Claude 负责总体方案与代码审查，GPT 负责 Python 计算核心与后端，
Gemini 负责前端。所有需求决策、验收和合并由学生本人完成。协作规则见 [`AGENTS.md`](AGENTS.md)。

## 数据来源与引用

- Musa, J. D. (1979). *Software Reliability Data*. Bell Telephone Laboratories；经 Data & Analysis Center for Software (DACS) 发布。
- Okamura, H. *Rsrat: A Software Reliability Assessment Tool with NHPP-Based Models* (v1.6.4). https://github.com/SwReliab/Rsrat （MIT License）
- 张德平.《软件系统可靠性分析基础与实践》. 清华大学出版社, 2025.

详见 [`datasets/README.md`](datasets/README.md)。
