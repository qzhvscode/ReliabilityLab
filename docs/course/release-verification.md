# T8.2 发布前验证

以 GitHub 全新克隆的 `8685e77` 为功能基线。使用 Windows、Python 3.12、Node.js 22.16.0 和 MySQL 8.0.46。依赖安装在新虚拟环境和全新 `node_modules` 中。

## 安装与启动

按 [README](../../README.md#一键启动演示) 创建虚拟环境、安装 Core/API 及前端依赖，再执行启动器。验收使用 `-NoBrowser`，由浏览器测试单独打开入口。

| 验收项 | 核对点 |
|---|---|
| SQLite 一键演示 | API 健康状态和 Web 入口通过，预置 sys1 滚动、留出各一个实验。 |
| MySQL `-UseEnv` | 使用新克隆中的临时配置与独立 MySQL 8 库。Web 与 API 通过，迁移版本是 `0006_model_advice`，导入 36 个数据集条目并预置 2 个实验。 |
| 离线运行 | 安装完成后保留回环地址。浏览器拒绝外部请求，后端测试进程只允许回环连接。通过 12 个页面冒烟和 14 项端到端测试。离线 tohma 推荐使用 12 个共同验证点。 |
| DeepSeek 边界 | 未配置时助手显示禁用，离线模型推荐继续使用本地目录 |

发布前的断网检查只限制测试进程和浏览器网络，不修改整台机器的网络设置。

## 测试计数

| 测试 | Windows 全新克隆通过 | `8685e77` 的 GitHub CI 通过 |
|---|---:|---:|
| Core | 406 | 406 |
| API（含 SQLite、MySQL 8） | 137 | 137 |
| Web | 44 | 44 |
| E2E | 14 | 14 |

[基线 CI](https://github.com/qzhvscode/ReliabilityLab/actions/runs/46564393582)

本机首次 Edge 端到端运行出现浏览器关闭异常。随后使用本机 Chrome、关闭 Playwright trace，保留同样的 14 项测试和网络约束，全部通过。

Ruff、分层、ESLint、TypeScript 与前端生产构建均通过。构建仍报告 ECharts 分块超过 Vite 的默认体积提醒阈值。发布变更见 [CHANGELOG](../../CHANGELOG.md)。`v0.9.0` 和 `v1.0.0` 的标签由项目负责人按任务卡顺序操作。
