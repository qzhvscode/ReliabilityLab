"""Render a talk outline from ordered charts and existing findings."""

from collections.abc import Iterable
from dataclasses import dataclass
from html import escape


@dataclass(frozen=True)
class TalkChart:
    """One ordered export section, preserving the input findings text."""

    page_title: str
    chart_title: str
    findings: tuple[str, ...]
    annotations: tuple[str, ...]


def render_talk(charts: Iterable[TalkChart]) -> str:
    """Render findings verbatim and visually distinguish user annotation quotations."""
    lines = ["# ReliabilityLab 答辩讲稿", ""]
    for chart in charts:
        lines.extend([f"## {chart.page_title} · {chart.chart_title}", "", "### 系统解读", ""])
        for statement in chart.findings:
            lines.extend([statement, ""])
        lines.extend(["### 本人批注", ""])
        for note in chart.annotations:
            lines.extend("> " + escape(line, quote=False) for line in note.splitlines())
            lines.append("")
    return "\n".join(lines) + "\n"
