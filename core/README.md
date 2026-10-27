# reliabilitylab（计算核心）

ReliabilityLab 的 Python 计算包，不依赖数据库和 Web。

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows；Linux/macOS 用 source .venv/bin/activate
pip install -e "core[dev,data]"
pytest core
lint-imports --config core/pyproject.toml
rlab version
```

分层说明见仓库根目录 `AGENTS.md` 和 `docs/adr/ADR-003-五层架构与依赖方向.md`。
