# api（FastAPI 后端）

职责：把 `core/` 的计算能力通过 REST 暴露给前端，并把数据集、实验、模型运行结果持久化到本机 MySQL 8。

- 技术栈：FastAPI、Pydantic v2、SQLAlchemy 2.x、Alembic、PyMySQL
- 接口契约：`docs/api/openapi.yaml`，由代码生成（`python -m reliabilitylab_api.openapi_export`），`api/tests` 断言两者一致
- 数据库配置：读取根目录 `.env`，参考 `.env.example`
- 核心包不依赖本目录；本目录依赖 `core/`

## 端点

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 服务与数据库状态；数据库不可用时返回 503 |
| GET | `/datasets` | 数据集列表（口径、失效数、单位、趋势类别） |
| GET | `/datasets/{name}` | 元数据、EDA 摘要、Laplace 序列与趋势判定理由 |
| GET | `/models` | 模型注册表与 ModelCard |
| POST | `/experiments` | 同步运行实验、写入数据库并返回摘要 |
| GET | `/experiments` | 最近的实验列表 |
| GET | `/experiments/{id}` | 每个模型的状态、参数与指标（含共同评分点） |
| GET | `/experiments/{id}/predictions` | 逐点预测，可按 `model` 过滤 |

请求与响应均为 Pydantic 模型；NaN 与 inf 序列化为 `null`，并保留 `status`。非法数据集、模型或窗口返回 422 与中文说明；实验无法保存（数据集未导入或校验和不一致）返回 409。

## 启动与测试

```powershell
# 仓库根目录
pip install -e "core[dev,data]" -e "api[dev]"
uvicorn reliabilitylab_api.main:app --reload
pytest api/tests
```

启动前需按根 README 完成 `.env` 配置与 `alembic upgrade head`、`python -m reliabilitylab_api.import_data`。

## 后台实验、上传预览与数据体检（T7.5）

- `POST /experiment-jobs` 接受与 `POST /experiments` 相同的请求，先校验再排队，返回 202 与任务号；`GET /experiment-jobs/{id}` 查进度，`DELETE` 请求取消。两条路径调用同一个 `run_experiment`，结果一致。
- 进度 `done / total` 是**预测步数**，不是时间估计。取消在下一步生效；正在调参（BP / SVR）或保存时要等那一段结束。取消与失败都不保存任何结果。
- 任务只存在服务进程内存中，一次运行一个，最多 10 个未完成。**重启会丢失未完成的实验**，不适合多进程部署（`--workers` 大于 1）。
- `POST /datasets/preview` 只解析不保存，给出建议口径与逐口径检查；口径最终由用户确认。多列文件用 `column`（从 0 开始）指定列。
- `DELETE /datasets/{name}` 删除上传的数据集及其批注，内置数据集不能删除。已有实验使用时返回 409；加 `with_experiments=true` 才会连同实验一起删除。
- `GET /datasets/{name}/health` 逐项检查样本量、零间隔、重复取值、记录粒度、离群与最长间隔；不修改数据。

端到端测试（临时 SQLite，使用系统 Edge / Chrome，占用 8000 与 5173 端口）：

```powershell
cd web
$env:RLAB_PYTHON = "../.venv/Scripts/python.exe"
npm run e2e
```
