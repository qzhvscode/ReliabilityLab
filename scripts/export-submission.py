"""Build eleven editable Word documents and PDFs from the course Markdown.

Requires Pandoc, Mermaid CLI, Python python-docx/pywin32/PyMuPDF and desktop Word.
Set PANDOC and PUPPETEER_EXECUTABLE_PATH when those tools are not on PATH.
Run generate-submission-evidence.py and capture real Web screenshots first.
"""

import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import fitz
import win32com.client
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts/submission"
RENDER = OUT / "render"
DOCS = OUT / "documents"
PANDOC = os.environ.get("PANDOC", "pandoc")
FENCE = re.compile(
    r"(?m)^(?:~~~|"
    + chr(96) * 3
    + r")mermaid\s*\n(.*?)^(?:~~~|"
    + chr(96) * 3
    + r")\s*$",
    re.DOTALL,
)
IMAGES = re.compile(r"!\[([^\]]*)\]\(([^)\n]+)\)")


def render_graph(source, name):
    mmd, png = (RENDER / f"{name}.{ext}" for ext in ("mmd", "png"))
    from PIL import Image

    if png.exists() and mmd.exists() and mmd.read_text(encoding="utf-8") == source:
        with Image.open(png) as result:
            result.verify()
        return png
    mmd.write_text(source, encoding="utf-8")
    png.unlink(missing_ok=True)
    process = subprocess.run(
        [
            "cmd",
            "/d",
            "/c",
            "mmdc",
            "-i",
            str(mmd),
            "-o",
            str(png),
            "-b",
            "white",
            "-s",
            "2",
        ],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if process.returncode and not ("EPERM" in process.stderr and png.is_file()):
        raise RuntimeError(process.stderr or process.stdout)
    with Image.open(png) as result:
        result.verify()
    return png


def prepare(source):
    text = source.read_text(encoding="utf-8-sig")
    text = text.replace("$" + chr(96), "$").replace(chr(96) + "$", "$")
    title, text = text.split("\n", 1)
    title = title.removeprefix("# ").strip()
    graphs = list(FENCE.finditer(text))

    def one(pair):
        index, match = pair
        return render_graph(match.group(1), f"{source.stem}-{index + 1}")

    with ThreadPoolExecutor(max_workers=2) as pool:
        figures = list(pool.map(one, enumerate(graphs)))
    for match, figure in zip(reversed(graphs), reversed(figures)):
        text = (
            text[: match.start()]
            + f"\n![算法与系统流程]({figure.as_posix()})\n"
            + text[match.end() :]
        )
    count = 0

    def image(match):
        nonlocal count
        count += 1
        image_path = (source.parent / match.group(2)).resolve()
        if not image_path.is_file():
            raise FileNotFoundError(image_path)
        return f"![图 {count}  {match.group(1)}]({image_path.as_posix()})"

    text = IMAGES.sub(image, text)
    lines = text.splitlines()
    table_number = 0
    result = []
    for i, line in enumerate(lines):
        if line.lstrip().startswith("|") and (
            i == 0 or not lines[i - 1].lstrip().startswith("|")
        ):
            table_number += 1
            result.extend(["", f"表 {table_number}  本节计算结果与参数说明", ""])
        result.append(line)
    rendered = RENDER / f"{source.stem}.md"
    cover = f"# {title}\n\n姓名：____________________\n\n学号：____________________\n\n班级：____________________\n\n指导教师：________________\n\n"
    rendered.write_text(cover + "\n".join(result), encoding="utf-8")
    return rendered


def set_font(style, latin="Times New Roman", chinese="宋体", size=11):
    style.font.name = latin
    style.font.size = Pt(size)
    style.element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), chinese)


def format_word(path):
    doc = Document(path)
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.3)
    section.bottom_margin = Cm(2.3)
    section.left_margin = Cm(2.4)
    section.right_margin = Cm(2.1)
    for style in doc.styles:
        if style.type == 1:
            set_font(style)
            if style.name.startswith("Heading"):
                set_font(
                    style, chinese="黑体", size=14 if style.name == "Heading 1" else 12
                )
    doc.styles["Normal"].paragraph_format.line_spacing = 1.2
    # The first heading and the four identity fields form a separate cover.
    cover = next(p for p in doc.paragraphs if p.style.name == "Heading 1")
    cover.style = doc.styles["Title"]
    set_font(doc.styles["Title"], chinese="黑体", size=22)
    cover.alignment = 1
    cover.paragraph_format.space_before = Pt(125)
    cover.paragraph_format.space_after = Pt(32)
    identity = [
        p
        for p in doc.paragraphs
        if any(
            p.text.startswith(label)
            for label in ("姓名：", "学号：", "班级：", "指导教师：")
        )
    ]
    for paragraph in identity:
        paragraph.alignment = 1
        paragraph.paragraph_format.space_after = Pt(14)
    if identity:
        last = identity[-1]
        body = doc.element.body
        # Pandoc places the TOC before the content; move it after the cover.
        toc = next(iter(body.xpath("./w:sdt")), None)
        if toc is not None:
            last._p.addnext(toc)
            first_toc = next(toc.iter(qn("w:p")), None)
            if first_toc is not None:
                props = first_toc.find(qn("w:pPr"))
                if props is None:
                    props = OxmlElement("w:pPr")
                    first_toc.insert(0, props)
                props.append(OxmlElement("w:pageBreakBefore"))
                for el in first_toc.iter(qn("w:t")):
                    if el.text == "Table of Contents":
                        el.text = "目录"
            following = toc.getnext()
        else:
            following = last._p.getnext()
        if following is not None and following.tag == qn("w:p"):
            props = following.find(qn("w:pPr"))
            if props is None:
                props = OxmlElement("w:pPr")
                following.insert(0, props)
            props.append(OxmlElement("w:pageBreakBefore"))
    for paragraph in doc.paragraphs:
        if paragraph.style.name in ("Heading 1", "Heading 2"):
            paragraph.paragraph_format.keep_with_next = True
        if paragraph._p.xpath(".//w:drawing"):
            paragraph.alignment = 1
    for shape in doc.inline_shapes:
        ratio = min(1, Cm(16) / shape.width, Cm(12) / shape.height)
        shape.width = int(shape.width * ratio)
        shape.height = int(shape.height * ratio)
    for table in doc.tables:
        table.autofit = True
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    for run in para.runs:
                        run.font.size = Pt(9)
                        run.font.name = "Times New Roman"
                        run._element.get_or_add_rPr().rFonts.set(
                            qn("w:eastAsia"), "宋体"
                        )
    footer = section.footer.paragraphs[0]
    footer.alignment = 1
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)
    doc.save(path)


def export():
    RENDER.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)
    course = ROOT / "docs/course"
    sources = [
        course / "algorithm-design.md",
        *sorted((course / "algorithms").glob("*.md")),
        course / "report.md",
        course / "operation-guide.md",
    ]
    if len(sys.argv) > 1:
        sources = [source for source in sources if source.stem in sys.argv[1:]]
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    qa = []
    try:
        for source in sources:
            print("Exporting", source.name, flush=True)
            rendered = prepare(source)
            target = DOCS / (source.stem + ".docx")
            args = [
                PANDOC,
                str(rendered),
                "-f",
                "markdown+tex_math_dollars",
                "-o",
                str(target),
            ]
            if source.stem == "report":
                args += ["--toc", "--toc-depth=2", "-M", "toc-title=目录"]
            subprocess.run(args, check=True)
            format_word(target)
            document = word.Documents.Open(str(target.resolve()))
            try:
                for toc in document.TablesOfContents:
                    toc.Update()
                document.Fields.Update()
                document.Save()
                document.ExportAsFixedFormat(str(target.with_suffix(".pdf")), 17)
            finally:
                document.Close(False)
            with fitz.open(target.with_suffix(".pdf")) as pdf:
                for i, page in enumerate(pdf, 1):
                    text = page.get_text()
                    if not text.strip() or "\ufffd" in text:
                        raise ValueError(
                            f"Page {i}: empty or unreadable text in {target.name}"
                        )
                    page.get_pixmap(matrix=fitz.Matrix(0.6, 0.6)).save(
                        RENDER / f"{source.stem}-page-{i:02}.png"
                    )
                qa.append(f"{target.name}: {len(pdf)} pages")
    finally:
        word.Quit()
    check_file = OUT / "export-check.txt"
    if len(sys.argv) > 1 and check_file.exists():
        prefixes = {line.split(":")[0] for line in qa}
        qa = [
            line
            for line in check_file.read_text(encoding="utf-8").splitlines()
            if line.split(":")[0] not in prefixes
        ] + qa
    check_file.write_text("\n".join(qa) + "\n", encoding="utf-8")


if __name__ == "__main__":
    export()
