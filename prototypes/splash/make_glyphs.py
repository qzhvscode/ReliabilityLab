"""Extract single-stroke glyphs from EMS Allure (SIL OFL 1.1).

Writes them into splash-demo.html and into the workbench component
web/src/components/splash/glyphs.ts.

Each glyph keeps its pen strokes in drawing order, as polylines in font units
(y up, 1000 per em). Run after changing the character set:

    python make_glyphs.py
"""

import json
import pathlib
import re
import string

here = pathlib.Path(__file__).parent
font = (here / "EMSAllure.svg").read_text(encoding="utf-8")
wanted = set(string.ascii_letters + " ")
glyphs = {}
for tag in re.findall(r"<glyph\b[^>]*>", font):
    char = re.search(r'unicode="([^"]*)"', tag)
    if not char:
        continue
    char = char.group(1)
    if char not in wanted:
        continue
    advance = float(re.search(r'horiz-adv-x="([^"]+)"', tag).group(1))
    strokes = []
    path = re.search(r'\sd="([^"]*)"', tag)
    for part in re.split(r"(?=M)", path.group(1) if path else ""):
        numbers = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", part)]
        if len(numbers) >= 4:
            strokes.append([round(v, 1) for v in numbers])
    glyphs[char] = {"w": advance, "s": strokes}
assert wanted <= set(glyphs), wanted - set(glyphs)

page = here / "splash-demo.html"
html = page.read_text(encoding="utf-8")
data = json.dumps(glyphs, separators=(",", ":"))
html, count = re.subn(
    r"(/\* GLYPHS-BEGIN \*/).*?(/\* GLYPHS-END \*/)",
    lambda m: m.group(1) + data + m.group(2),
    html,
    flags=re.S,
)
assert count == 1
page.write_text(html, encoding="utf-8", newline="\n")
module = here.parents[1] / "web" / "src" / "components" / "splash" / "glyphs.ts"
module.write_text(
    "// 由 prototypes/splash/make_glyphs.py 生成，不要手改。\n"
    "// 单线连笔字体 EMS Allure 的笔画骨架（SIL Open Font License 1.1）：\n"
    "// 每个字形按书写顺序列出笔画折线，字体单位，y 轴向上，w 是字宽。\n"
    "export interface Glyph {\n  w: number;\n  s: number[][];\n}\n\n"
    f"export const GLYPHS: Record<string, Glyph> = {data};\n",
    encoding="utf-8",
    newline="\n",
)
print(len(glyphs), "glyphs,", len(data), "bytes")
