"""Run the course number checker against recorded experiment outputs."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

OUTPUTS = (
    "ntds-independent.txt",
    "ntds-textbook.txt",
    "ntds-audit.txt",
    "sys1-diagnosis.txt",
    "sys1-conclude.txt",
    "sys1-recommend.txt",
    "tohma-recommend.txt",
    "sys1g-go.txt",
    "sys1-eda.txt",
    "sys1-iss.txt",
    "sys1g-recommend.txt",
    "historical-ci.txt",
    "ci-summary.txt",
)
DOCUMENTS = (
    "docs/course/report.md",
    "docs/course/algorithm-design.md",
    *(f"docs/progress/week-{week:02}.md" for week in range(1, 8)),
    "docs/course/defense/questions.md",
)
NUMBER = re.compile(r"(?<![A-Za-z0-9_.])[+−-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?( *%)?")
CONSTANTS = {
    "comparable_coverage": r"coverage\[name\] >= (\d+\.\d+)",
    "tie": r"\bTIE = ([0-9e-]+)",
    "report_budget": r"BUDGET_SECONDS = (\d+\.\d+)",
}


def values(line: str) -> list[float]:
    return [
        float(match[0].rstrip(" %").replace("−", "-")) / (100 if match[1] else 1)
        for match in NUMBER.finditer(line)
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path, help="report-sources.md output directory")
    parser.add_argument(
        "audit", type=Path, help="directory for audit JSON, outside results"
    )
    args = parser.parse_args()
    results = args.results.resolve()
    audit = args.audit.resolve()
    if audit == results or results in audit.parents:
        parser.error("audit output must be outside the experiment results directory")
    audit.mkdir(parents=True, exist_ok=True)
    text = {}
    for filename in OUTPUTS:
        lines = (results / filename).read_text(encoding="utf-8-sig").splitlines()
        text[filename] = {
            str(index): parsed
            for index, line in enumerate(lines, 1)
            if not line.startswith(("图:", "报告:")) and (parsed := values(line))
        }
    raw = (results / "protocol-constants.txt").read_text(encoding="utf-8-sig")
    text["protocol-constants.txt"] = {
        key: float(re.search(pattern, raw).group(1))
        for key, pattern in CONSTANTS.items()
    }
    (results / "normalized-stdout.json").write_text(
        json.dumps(text, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print("file\tnumber occurrences\tstrong\tweak\tunmatched")
    for document in DOCUMENTS:
        source = Path(document)
        result = subprocess.run(
            [
                sys.executable,
                "-X",
                "utf8",
                "-m",
                "reliabilitylab.cli",
                "check-numbers",
                document,
                "--against",
                str(results),
            ],
            capture_output=True,
            check=True,
            encoding="utf-8",
        )
        check = json.loads(result.stdout)
        original = source.read_text(encoding="utf-8-sig")
        for match in check["matches"]:
            match["line"] = original.count("\n", 0, match["start"]) + 1
        name = f"{source.stem}.json"
        (audit / name).write_text(
            json.dumps(check, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(
            f"{document}\t{len(check['matches'])}\t{check['n_matched'] - check['n_weak']}"
            f"\t{check['n_weak']}\t{check['n_unmatched']}"
        )


if __name__ == "__main__":
    main()
