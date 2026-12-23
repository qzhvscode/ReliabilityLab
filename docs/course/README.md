# 课程交付物

| 交付物 | 文件 |
|---|---|
| 总体算法设计 | [algorithm-design.md](algorithm-design.md) |
| 独立算法设计 | [algorithms/](algorithms/)（九份） |
| 课程设计报告 | [report.md](report.md) · [数字来源与复现](report-sources.md) |
| 运行说明 | [operation-guide.md](operation-guide.md) |
| 录屏脚本 | [demo-video.md](defense/demo-video.md) |
| 提交包验证 | [submission-verification.md](submission-verification.md) |

## 生成提交包

在仓库根目录按 README 安装计算和前端依赖，启动真实演示服务。使用 Python 环境生成实验数据与图，执行 Web 截图脚本获取实际页面。若自定义端口，设置 RLAB_SUBMISSION_API 和 RLAB_SUBMISSION_WEB 为相应地址。

~~~powershell
.\.venv\Scripts\python.exe scripts\generate-submission-evidence.py
.\.venv\Scripts\python.exe scripts\analyze-submission.py
node web\submission-screenshots.mjs
python scripts\export-development-record.py --ref 提交或标签 --refresh
~~~

文档导出需要 Pandoc、Graphviz、Mermaid CLI、桌面 Word 和 Python 的 python-docx、pywin32、PyMuPDF、Pillow 包。Pandoc、Graphviz 和浏览器可通过 PANDOC、DOT、PUPPETEER_EXECUTABLE_PATH 环境变量指定。流程图源码为 Mermaid，导出时普通流程图转换为 Graphviz 绘制，含分组框的架构图仍由 Mermaid 绘制。输出位于 artifacts/submission/documents。

~~~powershell
python scripts\export-submission.py --student-name 你的姓名 --student-id 你的学号 --class-name 你的班级 --teacher 指导教师
powershell -ExecutionPolicy Bypass -File scripts\build-submission.ps1 -StudentId 你的学号 -StudentName 你的姓名 -Video '演示视频.mp4'
~~~

封面信息通过导出参数填写，不保存到仓库；不传参数时封面留空。组装脚本从指定 Git 提交导出源码，导出结果与真实实验输出均生成在 artifacts/submission 下，录屏由学生完成。提供录屏且本机装有 WinRAR 时，组装脚本同时生成“学号+姓名.rar”。开发记录由 export-development-record.py 从 Git 和 GitHub 导出（标题用词按脚本中的 WORDING 统一），需要已登录的 gh，放入提交包的“5_开发过程记录”。AI 协作、架构决策和答辩准备等开发过程文件按 .gitattributes 的 export-ignore 规则留在仓库中，不进入提交包。
