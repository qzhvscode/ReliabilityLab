"""从正在运行的演示系统读取一次 sys1 滚动实验的真实结果，写入 src/data.json（只读接口）。"""

import json
import pathlib
import sys
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:18000"
EXPERIMENT = sys.argv[2] if len(sys.argv) > 2 else "4"


def get(path):
    with urllib.request.urlopen(BASE + path) as response:
        return json.load(response)


events = get("/datasets/sys1/observations")["events"]
detail = get(f"/experiments/{EXPERIMENT}")
predictions = sorted(get(f"/experiments/{EXPERIMENT}/predictions?model=MO"), key=lambda p: p["index"])
ranking = get(f"/experiments/{EXPERIMENT}/comparison")["scopes"]["common"]["models"]
curves = {
    run["model"]: [[t, m] for t, m in zip(run["curve"]["t"], run["curve"]["m"], strict=True)][::4]
    + [[run["curve"]["t"][-1], run["curve"]["m"][-1]]]
    for run in detail["runs"]
    if run["model"] in ("GO", "MO")
}
start = predictions[0]["index"] - 1
assert [p["index"] for p in predictions] == list(range(start + 1, len(events) + 1))
for p in predictions:
    assert p["actual"] == events[p["index"] - 1]["interval"]
out = {
    "source": f"ReliabilityLab 实验 #{EXPERIMENT}，sys1，滚动一步评测",
    "start": start,
    "times": [e["time"] for e in events],
    "intervals": [e["interval"] for e in events],
    "predictions": [round(p["point"], 3) for p in predictions],
    "curves": curves,
    "mae": [{"model": m["model"], "value": m["metrics"]["mae"]} for m in ranking],
}
path = pathlib.Path(__file__).parent / "src" / "data.json"
path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
print(start, len(events), max(out["intervals"]), out["mae"], {k: len(v) for k, v in curves.items()})
