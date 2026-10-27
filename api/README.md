# api（FastAPI 后端）

第 3 周起由 GPT 实现。职责：把 `core/` 的计算能力通过 REST 暴露给前端，并把数据集、实验、模型运行结果持久化到本机 MySQL 8。

- 技术栈：FastAPI、Pydantic v2、SQLAlchemy 2.x、Alembic、PyMySQL
- 接口契约：`docs/api/openapi.yaml`（先定契约，后实现）
- 数据库配置：读取根目录 `.env`，参考 `.env.example`
- 核心包不依赖本目录；本目录依赖 `core/`
