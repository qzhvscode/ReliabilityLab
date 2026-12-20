"""从 Noto Serif SC 特粗体（SIL OFL 1.1）取出标题用到的字形轮廓，写入 src/glyphs.json。

先运行 npm install；需要 fonttools。标题文字改动后重新运行。
"""

import json
import pathlib
import re

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont

here = pathlib.Path(__file__).parent
need = set("".join(re.findall(r"title: \[(.*?)\]", (here / "src/type.js").read_text("utf-8"))))
need -= set("', ")
out = {}
for path in sorted((here / "node_modules/@fontsource/noto-serif-sc/files").glob("*-900-normal.woff")):
    if not need - set(out):
        break
    font = TTFont(path)
    cmap, glyphs, scale = font.getBestCmap(), font.getGlyphSet(), 1 / font["head"].unitsPerEm
    for char in sorted(need - set(out)):
        if ord(char) not in cmap:
            continue
        name = cmap[ord(char)]
        pen = DecomposingRecordingPen(glyphs)
        glyphs[name].draw(pen)
        path_data = []
        for op, points in pen.value:
            if op == "qCurveTo" and len(points) > 2:  # 拆成单段二次曲线
                *off, end = points
                for a, b in zip(off, off[1:]):
                    path_data.append(["Q", a, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)])
                path_data.append(["Q", off[-1], end])
            else:
                path_data.append([{"moveTo": "M", "lineTo": "L", "qCurveTo": "Q", "curveTo": "C"}.get(op, "Z"), *points])
        out[char] = {
            "w": round(glyphs[name].width * scale, 4),
            "d": [[c, *(round(v * scale, 4) for p in pts for v in p)] for c, *pts in path_data],
        }
missing = need - set(out)
assert not missing, missing
(here / "src/glyphs.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
print(len(out), "个字形")
