"""一键运行与 HTML 报告：编排各评测并渲染单文件报告。"""

from .html import render, write
from .pipeline import RunReport, RunSpec, run

__all__ = ["RunReport", "RunSpec", "render", "run", "write"]
