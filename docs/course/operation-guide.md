# ReliabilityLab 运行说明

## 安装

推荐 Windows、Python 3.12、Node.js 22。进入源码目录，在 PowerShell 执行以下命令。首次安装需要依赖包缓存或网络。

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e "core[dev,data]" -e "api[dev]"
npm ci --prefix web
~~~

## 启动与关闭

~~~powershell
powershell -ExecutionPolicy Bypass -File scripts\start-demo.ps1
powershell -ExecutionPolicy Bypass -File scripts\start-demo.ps1 -Stop
~~~

本地前端 http://localhost:5173，后端 http://127.0.0.1:8000/health。Windows 系统保留默认端口时，可使用以下命令切换端口：

~~~powershell
powershell -ExecutionPolicy Bypass -File scripts\start-demo.ps1 -ApiPort 18000 -WebPort 15173
~~~

切换后前端地址为 http://localhost:15173，后端地址为 http://127.0.0.1:18000/health。默认 SQLite 演示库位于 artifacts/demo.db，启动脚本执行数据库迁移并导入真实数据集。无需创建 API 密钥即可使用计算、图表和报告。AI 解释与推荐需自行配置兼容服务的密钥与网络。

## 计算复现

~~~powershell
.\.venv\Scripts\rlab.exe data inspect sys1
.\.venv\Scripts\rlab.exe board textbook
.\.venv\Scripts\rlab.exe run --dataset sys1 --models all --start 68 --tune --out reports/sys1
~~~

查看 reports/sys1/report.html。耗时调参提前运行。实验数据来自内置数据集，图表与指标由程序生成。录屏顺序见 demo-video.md。

## 测试

~~~powershell
.\.venv\Scripts\python.exe -m pytest core/tests
.\.venv\Scripts\python.exe -m pytest api/tests
npm test --prefix web
~~~

MySQL 专项测试需要另配 MySQL 8。端到端测试使用独立临时 SQLite 库，具体命令见源码 README 和 web/README.md。


