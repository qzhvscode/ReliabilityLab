"""Build twelve editable Word documents and PDFs from the course Markdown.

Requires Pandoc, Graphviz, Mermaid CLI, Python python-docx/pywin32/PyMuPDF and desktop Word.
Set PANDOC and PUPPETEER_EXECUTABLE_PATH when those tools are not on PATH.
Run generate-submission-evidence.py and capture real Web screenshots first.
"""

import argparse
import os
import re
import subprocess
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
DOT = os.environ.get("DOT", "dot")
FENCE = re.compile(
    r"(?m)^(?:~~~|"
    + chr(96) * 3
    + r")mermaid\s*\n(.*?)^(?:~~~|"
    + chr(96) * 3
    + r")\s*$",
    re.DOTALL,
)
IMAGES = re.compile(r"!\[([^\]]*)\]\(([^)\n]+)\)")
CAPTION = re.compile(r"<!--\s*(figure|table):\s*(.+?)\s*-->")
TAG = re.compile(r"\\tag\{([^}]*)\}")
HEADING = re.compile(r"(?m)^#{2,6}\s+(.+)$")


NODE = re.compile(r'(\w+)(?:\["([^"]*)"\]|\{"([^"]*)"\})?')
EDGE = re.compile(r'\s*(?:--\s*(?:"([^"]*)"|([^"\s][^-]*?))\s*-->|-->)\s*')


def to_dot(source):
    """Translate a plain Mermaid flowchart to DOT; None when it uses other syntax.

    Mermaid draws square diamonds and puts every exit on its own rank, so long
    flowcharts shrink below readable size on a page. Here decisions are flat and
    an exit sits beside the decision that leads to it.
    """
    boxes, diamonds, edges = {}, {}, []
    lines = [line.strip() for line in source.splitlines() if line.strip()]
    for line in lines[1:]:
        if line.startswith(("subgraph", "end", "%%")) or "[(" in line:
            return None
        match = NODE.match(line)
        if not match:
            return None
        previous = None
        label = ""
        while True:
            name, box, diamond = match.groups()
            if box is not None:
                boxes[name] = box
            if diamond is not None:
                diamonds[name] = diamond
            if previous:
                edges.append((previous, name, label))
            rest = line[match.end() :]
            if not rest.strip():
                break
            arrow = EDGE.match(rest)
            match = NODE.match(rest, arrow.end()) if arrow else None
            if not match:
                return None
            line, previous = rest, name
            label = arrow.group(1) or arrow.group(2) or ""
    order = list(dict.fromkeys(n for a, b, _ in edges for n in (a, b)))
    if set(order) - set(boxes) - set(diamonds):
        return None
    starts = {a for a, _, _ in edges}
    exits = {}
    for a, b, _ in edges:
        if b not in starts and a in diamonds:
            exits.setdefault(b, a)
    last = order[-1] if order[-1] in exits else None
    finals = {b: a for b, a in exits.items() if b.startswith("X") or b != last}

    def text(value):
        return value.replace("<br/>", "\\n").replace('"', '\\"')

    position = {name: i for i, name in enumerate(order)}
    out = [
        "digraph {",
        'graph [ranksep=0.13, nodesep=0.35, dpi=220, fontname="Microsoft YaHei"];',
        'node [fontname="Microsoft YaHei", fontsize=11, penwidth=1, color="#4a6a8a"];',
        'edge [fontname="Microsoft YaHei", fontsize=10, arrowsize=0.7, color="#555555"];',
    ]
    for name in order:
        if name in diamonds:
            label = text(diamonds[name])
            style = (
                'shape=diamond, margin="0.02,0.02", style=filled, fillcolor="#fdf3dc"'
            )
        else:
            label = text(boxes[name])
            fill = "#f7e4e0" if name.startswith("X") else "#eaf1f8"
            style = (
                'shape=box, style="rounded,filled", margin="0.12,0.06", height=0.3, '
                f'fillcolor="{fill}"'
            )
        out.append(f'{name} [label="{label}", {style}];')
    for a, b, label in edges:
        extra = ""
        if finals.get(b) == a:
            out.append(f"{{rank=same; {a}; {b};}}")
        elif b in finals or position[b] < position[a]:
            extra = ", constraint=false"
        out.append(f'{a} -> {b} [label=" {text(label)} "{extra}];')
    return "\n".join([*out, "}"])


def render_graph(source, name):
    dot = to_dot(source)
    if dot:
        png = RENDER / f"{name}.png"
        (RENDER / f"{name}.mmd").unlink(missing_ok=True)
        # Read the image from stdout: dot cannot open non-ASCII paths on Windows.
        drawn = subprocess.run(
            [DOT, "-Tpng"], input=dot.encode("utf-8"), check=True, capture_output=True
        )
        png.write_bytes(drawn.stdout)
        return png
    return render_mermaid(source, name)


def render_mermaid(source, name):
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


def section_title(text):
    headings = list(HEADING.finditer(text))
    return re.sub(r"^\d+\.\s*", "", headings[-1].group(1)) if headings else ""


def prepare(source):
    text = source.read_text(encoding="utf-8-sig")
    text = text.replace("$" + chr(96), "$").replace(chr(96) + "$", "$")
    # Pandoc drops \tag; a "#" run marks the number for number_equations().
    text = TAG.sub(lambda m: rf"\#\text{{({m.group(1)})}}", text)
    title, text = text.split("\n", 1)
    title = title.removeprefix("# ").strip()
    graphs = list(FENCE.finditer(text))

    def one(pair):
        index, match = pair
        return render_graph(match.group(1), f"{source.stem}-{index + 1}")

    with ThreadPoolExecutor(max_workers=2) as pool:
        figures = list(pool.map(one, enumerate(graphs)))
    for index in reversed(range(len(graphs))):
        match, figure = graphs[index], figures[index]
        prefix = text[: match.start()].rstrip()
        explicit = CAPTION.search(prefix.splitlines()[-1]) if prefix else None
        caption = (
            explicit.group(2) if explicit and explicit.group(1) == "figure" else ""
        )
        if not caption:
            heading = section_title(prefix)
            if source.stem == "report" and index in (0, 1):
                caption = ("五层系统架构与依赖关系", "数据分析与报告生成流程")[index]
            elif source.stem == "algorithm-design" and index in (0, 1):
                caption = ("系统架构及模块依赖", "极大似然参数估计流程")[index]
            elif source.parent.name == "algorithms":
                caption = title.removesuffix("算法设计文档").strip() + " 求解流程"
            else:
                caption = heading + "流程"
        if explicit and explicit.group(1) == "figure":
            prefix = prefix[: prefix.rfind("<!--")].rstrip()
        text = prefix + f"\n\n![{caption}]({figure.as_posix()})\n" + text[match.end() :]
    count = 0

    def image(match):
        nonlocal count
        count += 1
        image_path = (source.parent / match.group(2)).resolve()
        if image_path.name == "accuracy_bars.png":
            print_chart = image_path.with_name("accuracy_bars_print.png")
            if print_chart.is_file():
                image_path = print_chart
        if not image_path.is_file():
            raise FileNotFoundError(image_path)
        caption = match.group(1)
        caption = re.sub(r"(?<!-)--(?=[a-z])", r"\\-\\-", caption)
        caption = re.sub(r"[–—](?=dataset\b)", r"\\-\\-", caption)
        return f"![图 {count}  {caption}]({image_path.as_posix()})"

    text = IMAGES.sub(image, text)
    lines = text.splitlines()
    table_number = 0
    result = []
    caption = None
    for i, line in enumerate(lines):
        annotation = CAPTION.fullmatch(line.strip())
        if annotation and annotation.group(1) == "table":
            caption = annotation.group(2)
            continue
        if line.lstrip().startswith("|") and (
            i == 0 or not lines[i - 1].lstrip().startswith("|")
        ):
            table_number += 1
            headers = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if caption is None:
                heading = section_title("\n".join(result))
                table_subject = "、".join(headers[:3])
                caption = f"{heading}（{table_subject}）" if heading else table_subject
            result.extend(["", f"表 {table_number}  {caption}", ""])
            caption = None
        result.append(line)
    rendered = RENDER / f"{source.stem}.md"
    cover = f"# {title}\n\n姓名：____________________\n\n学号：____________________\n\n班级：____________________\n\n指导教师：________________\n\n"
    rendered.write_text(cover + "\n".join(result), encoding="utf-8")
    return rendered


def set_font(style, latin="Times New Roman", chinese="宋体", size=11):
    style.font.name = latin
    style.font.size = Pt(size)
    style.element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), chinese)


def number_equations(doc):
    """Turn "formula # (5.11)" into Word's native right-aligned equation number."""
    for math in doc.element.body.iter(qn("m:oMath")):
        if math.getparent().tag != qn("m:oMathPara"):
            continue
        if not any(t.text == "#" for t in math.iter(qn("m:t"))):
            continue
        array, props = OxmlElement("m:eqArr"), OxmlElement("m:eqArrPr")
        distance, row = OxmlElement("m:maxDist"), OxmlElement("m:e")
        distance.set(qn("m:val"), "1")
        props.append(distance)
        row.extend(list(math))
        array.extend([props, row])
        math.append(array)


def format_word(path, identity_fields):
    doc = Document(path)
    number_equations(doc)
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
    cover.paragraph_format.space_before = Pt(125 if path.stem == "report" else 48)
    cover.paragraph_format.space_after = Pt(32 if path.stem == "report" else 20)
    identity = [
        p
        for p in doc.paragraphs
        if any(
            p.text.startswith(label)
            for label in ("姓名：", "学号：", "班级：", "指导教师：")
        )
    ]
    for paragraph in identity:
        for label, value in identity_fields.items():
            if value and paragraph.text.startswith(label):
                paragraph.text = label + value
        paragraph.alignment = 1
        paragraph.paragraph_format.space_after = Pt(14 if path.stem == "report" else 7)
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
        if (
            path.stem == "report"
            and following is not None
            and following.tag == qn("w:p")
        ):
            props = following.find(qn("w:pPr"))
            if props is None:
                props = OxmlElement("w:pPr")
                following.insert(0, props)
            props.append(OxmlElement("w:pageBreakBefore"))
    for paragraph in doc.paragraphs:
        if paragraph.style.name.startswith("Heading"):
            paragraph.paragraph_format.keep_with_next = True
            paragraph.paragraph_format.space_before = Pt(8)
            paragraph.paragraph_format.space_after = Pt(4)
        if paragraph._p.xpath(".//w:drawing"):
            paragraph.alignment = 1
            paragraph.paragraph_format.keep_with_next = True
            paragraph.paragraph_format.space_before = Pt(3)
            paragraph.paragraph_format.space_after = Pt(2)
        if paragraph.style.name in ("Image Caption", "Caption") or re.match(
            r"^[图表] \d+ ", paragraph.text
        ):
            is_table = paragraph.text.startswith("表 ")
            paragraph.paragraph_format.keep_with_next = is_table
            if not is_table:
                paragraph.alignment = 1
            paragraph.paragraph_format.space_before = Pt(3)
            paragraph.paragraph_format.space_after = Pt(5)
            paragraph.paragraph_format.line_spacing = 1.0
    for shape in doc.inline_shapes:
        description = shape._inline.docPr.get("descr", "")
        if "流程" in description or "架构" in description:
            compact = path.stem in ("report", "development-record")
            maximum_height = 12 if compact else 19
        elif path.stem == "report" and "精度柱状图" not in description:
            maximum_height = 9.5
        else:
            maximum_height = 12
        ratio = min(1, Cm(16) / shape.width, Cm(maximum_height) / shape.height)
        shape.width = int(shape.width * ratio)
        shape.height = int(shape.height * ratio)
    for table in doc.tables:
        table.autofit = True
        if table.rows:
            table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        for index, row in enumerate(table.rows):
            for cell in row.cells:
                for para in cell.paragraphs:
                    # Short tables stay on one page.
                    if len(table.rows) <= 15 and index < len(table.rows) - 1:
                        para.paragraph_format.keep_with_next = True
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


def export(options):
    RENDER.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)
    course = ROOT / "docs/course"
    sources = [
        course / "algorithm-design.md",
        *sorted((course / "algorithms").glob("*.md")),
        course / "report.md",
        course / "operation-guide.md",
        course / "development-record.md",
    ]
    if options.documents:
        sources = [source for source in sources if source.stem in options.documents]
        unknown = set(options.documents) - {source.stem for source in sources}
        if unknown:
            raise ValueError(f"Unknown document names: {sorted(unknown)}")
    identity_fields = {
        "姓名：": options.student_name,
        "学号：": options.student_id,
        "班级：": options.class_name,
        "指导教师：": options.teacher,
    }
    if any("\n" in value or "\r" in value for value in identity_fields.values()):
        raise ValueError("Cover fields must be single-line text")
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
                "--fail-if-warnings",
                str(rendered),
                "-f",
                "markdown+tex_math_dollars",
                "-o",
                str(target),
            ]
            if source.stem == "report":
                args += ["--toc", "--toc-depth=2", "-M", "toc-title=目录"]
            subprocess.run(args, check=True)
            format_word(target, identity_fields)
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
    if options.documents and check_file.exists():
        prefixes = {line.split(":")[0] for line in qa}
        qa = [
            line
            for line in check_file.read_text(encoding="utf-8").splitlines()
            if line.split(":")[0] not in prefixes
        ] + qa
    check_file.write_text("\n".join(qa) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("documents", nargs="*", help="Optional document stems")
    parser.add_argument("--student-name", default="")
    parser.add_argument("--student-id", default="")
    parser.add_argument("--class-name", default="")
    parser.add_argument("--teacher", default="")
    export(parser.parse_args())
