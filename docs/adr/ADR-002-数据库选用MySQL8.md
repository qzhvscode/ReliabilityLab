# ADR-002 数据库选用本机 MySQL 8

- 状态：已接受（2026-10-27）
- 决策人：用户；起草：Claude

## 背景

用户本机已安装 MySQL Community Server 8.0.46（Windows 服务名 `MySQL80`），最终展示在本机进行。

## 决策

1. **MySQL 8 是唯一的运行数据库**，通过 SQLAlchemy 2.x + PyMySQL 访问，表结构由 Alembic 迁移管理。
2. 使用专用账号 `rlab`，连接信息放 `.env`（不提交），模板见 `.env.example`。
3. 计算核心 `core/` 不依赖数据库；只有 `api/` 负责持久化。
4. 测试：ORM 单元测试可使用 SQLite 内存库；CI 中的集成测试使用 GitHub Actions 的 MySQL 8 服务容器。SQLite 不作为运行模式。
5. 时间序列数据（失效记录）量小（≤ 数千行），用长表存储；模型参数、诊断信息等结构多变的数据用 MySQL 8 的 `JSON` 列。
6. 图表、报告等文件存放在本地 `artifacts/` 目录，数据库只存路径和 SHA-256。

## 后果

- 无需额外安装软件；符合用户偏好。
- 答辩前需确认 `MySQL80` 服务已启动；启动脚本会先做检查。
