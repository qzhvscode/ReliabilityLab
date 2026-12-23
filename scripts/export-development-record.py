"""Export the development record of the course submission from Git and GitHub.

Writes commit and pull-request tables (CSV), the branch graph and two figures.
No entry is left out. Titles are as stored except for the terms listed in WORDING.
GitHub answers are cached as JSON; pass --refresh to query them again (needs gh).
"""

import argparse
import csv
import json
import re
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts/submission/records"
FIGURES = ROOT / "artifacts/submission/evidence/development"
KINDS = {"feat": "功能", "fix": "修复", "docs": "文档", "test": "测试"}
KIND_COLORS = {
    "功能": "#2f5d8a",
    "修复": "#c2573a",
    "测试": "#5b9279",
    "文档": "#d9a441",
    "其他": "#9a9a9a",
}
CHECK_COLORS = {
    "通过": "#5b9279",
    "未通过": "#c2573a",
    "已取消": "#c9c9c9",
    "未启动": "#d9a441",
}
WORDING = {"GPT 任务卡": "AI 辅助任务卡"}
PR_FIELDS = "number,title,state,createdAt,mergedAt,headRefName"
RUN_FIELDS = "databaseId,conclusion,event,createdAt,headBranch"


def run(*args):
    result = subprocess.run(args, cwd=ROOT, check=True, capture_output=True, timeout=40)
    return result.stdout.decode("utf-8")


def gh(*args, attempts=5):
    for attempt in range(attempts):
        try:
            return json.loads(run("gh", *args))
        except (subprocess.SubprocessError, json.JSONDecodeError):
            if attempt == attempts - 1:
                raise


def started(item):
    """A run refused by GitHub (billing) is a failure in which no step was executed."""
    if item["conclusion"] != "failure":
        return True
    path = f"repos/{{owner}}/{{repo}}/actions/runs/{item['databaseId']}/jobs"
    return any(job["steps"] for job in gh("api", path)["jobs"])


def github(refresh):
    cache = FIGURES / "github.json"
    if refresh or not cache.is_file():
        pulls = gh(
            "pr", "list", "--state", "all", "--limit", "500", "--json", PR_FIELDS
        )
        runs = gh("run", "list", "--limit", "1000", "--json", RUN_FIELDS)
        with ThreadPoolExecutor(6) as pool:
            for item, value in zip(runs, pool.map(started, runs), strict=True):
                item["started"] = value
        cache.write_text(
            json.dumps({"pulls": pulls, "runs": runs}, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
    data = json.loads(cache.read_text(encoding="utf-8"))
    return data["pulls"], data["runs"]


def local(stamp):
    return datetime.fromisoformat(stamp).astimezone()


def minute(stamp):
    return local(stamp).strftime("%Y-%m-%d %H:%M")


def monday(stamp):
    day = local(stamp).date()
    return day.fromordinal(day.toordinal() - day.weekday())


def kind(subject):
    match = re.match(r"(\w+)(?:\([^)]*\))?!?:", subject)
    return KINDS.get(match.group(1), "其他") if match else "其他"


def outcome(item):
    if item["conclusion"] == "failure":
        return "未通过" if item["started"] else "未启动"
    return "通过" if item["conclusion"] == "success" else "已取消"


def reword(text):
    for old, new in WORDING.items():
        text = text.replace(old, new)
    return text


def write_csv(name, header, rows):
    with (OUT / name).open("w", encoding="utf-8-sig", newline="") as file:
        csv.writer(file).writerows([header, *rows])


def stacked(name, title, weeks, data, palette):
    count = Counter(data)
    names = [week.strftime("%m-%d") for week in weeks]
    figure, axis = plt.subplots(figsize=(8, 3.6), dpi=200)
    base = [0] * len(weeks)
    for label, color in palette.items():
        values = [count[week, label] for week in weeks]
        axis.bar(names, values, bottom=base, label=label, color=color, width=0.62)
        base = [a + b for a, b in zip(base, values, strict=True)]
    for x, total in enumerate(base):
        axis.text(x, total + max(base) * 0.015, total, ha="center", fontsize=9)
    axis.set(title=title, ylabel="次", ylim=(0, max(base) * 1.12))
    axis.set_xlabel("周（以周一日期表示）")
    axis.spines[["top", "right"]].set_visible(False)
    axis.legend(frameon=False, fontsize=9)
    figure.tight_layout()
    figure.savefig(FIGURES / name)
    plt.close(figure)
    print(title, dict(zip(names, base, strict=True)), dict(Counter(k for _, k in data)))


def export(ref, refresh):
    OUT.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
    log = run("git", "log", ref, "--format=%h%x1f%aI%x1f%P%x1f%s")
    commits = [line.split("\x1f") for line in log.splitlines()]
    pulls, runs = github(refresh)
    cutoff = local(run("git", "log", "-1", "--format=%cI", ref).strip())
    merged = [p for p in pulls if p["mergedAt"] and local(p["mergedAt"]) <= cutoff]
    merged.sort(key=lambda p: p["number"])
    runs = [r for r in runs if local(r["createdAt"]) <= cutoff]

    write_csv(
        "提交记录.csv",
        ["提交", "时间", "类别", "说明"],
        [
            [sha, minute(at), "合并" if " " in parents else kind(text), reword(text)]
            for sha, at, parents, text in reversed(commits)
        ],
    )
    write_csv(
        "合并请求.csv",
        ["编号", "标题", "分支", "创建时间", "合并时间"],
        [
            [
                p["number"],
                reword(p["title"]),
                p["headRefName"],
                minute(p["createdAt"]),
                minute(p["mergedAt"]),
            ]
            for p in merged
        ],
    )
    graph = run(
        "git",
        "log",
        ref,
        "--graph",
        "--date=short",
        "--decorate-refs=refs/tags",
        "--format=%h %ad%d %s",
    )
    (OUT / "分支与合并图.txt").write_text(reword(graph), encoding="utf-8-sig")

    changes = [
        (monday(at), kind(text))
        for _, at, parents, text in commits
        if " " not in parents
    ]
    checks = [(monday(r["createdAt"]), outcome(r)) for r in runs]
    first = min(week for week, _ in changes)
    last = max(week for week, _ in changes)
    days = range(first.toordinal(), last.toordinal() + 1, 7)
    weeks = [first.fromordinal(day) for day in days]
    stacked(
        "weekly-commits.png", "每周提交数（不含合并提交）", weeks, changes, KIND_COLORS
    )
    stacked("weekly-checks.png", "每周自动检查结果", weeks, checks, CHECK_COLORS)
    print("提交", len(commits), "合并提交", len(commits) - len(changes))
    print("合并请求", len(merged), "自动检查", len(runs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--refresh", action="store_true")
    options = parser.parse_args()
    export(options.ref, options.refresh)
