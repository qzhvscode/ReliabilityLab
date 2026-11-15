# ReliabilityLab Web 工作台前端

基于 React 18 + TypeScript + Vite + Apache ECharts 5 构建的软件可靠性分析与评测工作台。

## 设计风格

界面严格遵循古雅学者讲义与墨印风格（参考 [复习讲义书架](http://210.16.166.125:8080)）：
- **色彩体系**：宋韵羊皮纸底色（`#EEE0BB`）、深褐书墨（`#33281B`）、朱砂印红（`#8C2B1D`）、青黛与苔绿（`#2D4A6E`、`#5A6B28`）、浅泥金细线（`#B5A07A`）。
- **字体与版式**：宋体/楷体/衬线体版心、经典学术三线表、双线章节隔断、菱形印标。
- **图表质感**：基于 ECharts 定制羊皮纸主题，坐标轴采用浅泥金规线与墨色标签，无缝融入讲义背景。

## 科学正确性原则

- **前端只展示后端算出的结果**：不在前端计算、平滑、截断、插值或修正任何科学数值（包括参数、标准误、预测值、Laplace 因子、AIC 和推荐决策）。
- **空值与异常显式展示**：`null`、非有限值和优化未收敛等状态一律以“无”并附带原因显式呈现，严禁画成 0。
- **未收敛预测点隔离**：失效间隔预测对比图中，`no_finite_median` 等非 OK 预测点不计入数值曲线，而在横轴上以标记标示并提示原因。

## 快速启动

### 1. 启动后端 API（前置要求）

Web 工作台依赖 FastAPI 后端服务提供数据支持：

```bash
# 激活项目 Python 虚拟环境
cd ../
.venv\Scripts\activate

# 启动 FastAPI 服务（默认端口 8000）
uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. 启动前端开发服务器

```bash
cd web

# 安装依赖（Node 22）
npm install

# 启动开发服务器（默认端口 5173，自动反向代理 API）
npm run dev
```

浏览器访问：`http://localhost:5173`。

如需在脱离后端时以 MSW 模拟数据模式运行：
```bash
VITE_MOCK=true npm run dev
```

## 环境变量说明

| 变量名 | 说明 | 默认值 |
|---|---|---|
| `VITE_API_BASE` | 后端 REST API 基地址 | 空（由 Vite 开发代理或同源访问至 `http://127.0.0.1:8000`） |
| `VITE_MOCK` | 是否启用浏览器端 MSW 拦截模拟 | `false` |

## 接口代码生成

当前端与后端 openapi 契约同步时，运行以下命令从 `../docs/api/openapi.yaml` 重新生成强类型定义：

```bash
npm run gen:api
```

生成的目标文件为 `src/types/api.generated.ts`。

## CI 质量检查命令

CI 工作流在 Node 22 环境下依次执行以下命令，且全部严格通过：

```bash
# 1. 纯净安装依赖
npm ci

# 2. 代码规范与 Lint 检查
npm run lint

# 3. TypeScript 严格类型检查
npm run typecheck

# 4. 自动化单元与集成测试 (MSW 2 + Vitest)
npm test

# 5. 生产构建打包
npm run build
```

## 目录结构

```text
web/
├── index.html                 # 入口 HTML
├── package.json               # 依赖配置与 CI 脚本
├── tsconfig.json              # TypeScript 编译器配置
├── vite.config.ts             # Vite 配置与后端代理
├── vitest.config.ts           # 单元测试配置
├── src/
│   ├── main.tsx               # 应用挂载入口
│   ├── App.tsx                # 路由配置 (/datasets, /modeling, /experiments)
│   ├── api/
│   │   └── client.ts          # REST API 请求封装与 409/413/422 错误解析
│   ├── types/
│   │   ├── api.generated.ts   # openapi-typescript 自动生成定义
│   │   └── api.ts             # 扩展类型与第 5 周新字段声明
│   ├── mocks/
│   │   ├── data.ts            # MSW 模拟数据桩（注：模拟数据非计算结果）
│   │   ├── handlers.ts        # MSW 请求拦截处理器
│   │   ├── server.ts          # Vitest Node 运行时模拟服务
│   │   └── browser.ts         # 浏览器 ServiceWorker 拦截
│   ├── styles/
│   │   └── parchment.css      # 羊皮纸讲义与墨印配色、学术三线表与排版样式
│   ├── components/
│   │   ├── common/
│   │   │   └── EChart.tsx     # 羊皮纸主题 ECharts 封装
│   │   ├── layout/
│   │   │   └── AppLayout.tsx  # 顶部导航（含第 6 周标记）与页脚健康状态监控
│   │   └── datasets/
│   │       └── UploadDialog.tsx # 导入数据集对话框（CSV、口径、单位、截止时间）
│   ├── pages/
│   │   ├── datasets/
│   │   │   ├── DatasetListPage.tsx   # 数据集列表（筛选、来源、观测数）
│   │   │   └── DatasetDetailPage.tsx # 数据集详情（四张学术图、EDA卡片、H2推荐面板）
│   │   ├── modeling/
│   │   │   └── ModelingPage.tsx      # 新建实验（留出/滚动、模型多选、调参配置）
│   │   └── experiments/
│   │       ├── ExperimentListPage.tsx   # 实验历史列表
│   │       └── ExperimentDetailPage.tsx # 实验详情（状态审计、参数表、指标表、拟合图、预测对比图）
│   └── test/
│       ├── setup.ts           # Vitest 环境补丁与 MSW 生命周期管理
│       ├── test-utils.tsx     # React Query 与 MemoryRouter 测试渲染器
│       ├── G5.1-data.test.tsx # G5.1 验收测试 (W1 - W4)
│       └── G5.2-modeling.test.tsx # G5.2 验收测试 (M1 - M4)
```
