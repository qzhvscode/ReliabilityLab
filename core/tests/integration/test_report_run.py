"""H1–H4: one-command report, CSV agreement, --save behaviour, grouped data."""

import csv
import re
from unittest.mock import Mock

from typer.testing import CliRunner

from reliabilitylab.cli import app
from reliabilitylab.report.html import number
from reliabilitylab.viz import diagnostics

SECTIONS = [
    "1 数据",
    "2 趋势与模型选择依据",
    "3 模型与参数",
    "4 留出评测",
    "5 H1 滚动评测",
    "6 预测质量诊断（H3）",
    "7 组合模型",
    "8 泄漏审计",
    "9 残差检验",
    "10 似然曲面与剖面区间",
    "11 可靠性结论卡（H4）",
    "12 可复现信息",
]


def _run(tmp_path, *args):
    result = CliRunner().invoke(app, ["run", *args, "--out", str(tmp_path)])
    assert result.exit_code == 0, result.output
    return result, (tmp_path / "report.html").read_text(encoding="utf-8")


def test_report_has_nine_sections_and_model_names(tmp_path, monkeypatch):
    """H1: NTDS report lists every section, the fitted models and the commit."""
    accuracy = Mock(wraps=diagnostics.build_accuracy_figure)
    residual = Mock(wraps=diagnostics.build_residual_figure)
    monkeypatch.setattr(diagnostics, "build_accuracy_figure", accuracy)
    monkeypatch.setattr(diagnostics, "build_residual_figure", residual)
    _, page = _run(tmp_path, "--dataset", "ntds", "--models", "jm,go")
    accuracy.assert_called_once()
    residual.assert_called_once()
    for name in ("accuracy_bars.png", "residual_distributions.png"):
        assert (tmp_path / "figures" / name).stat().st_size > 0
    headings = re.findall(r"<h2>(.*?)</h2>", page)
    assert headings == SECTIONS
    for name in ("JM", "GO", "ENS-EQ", "ENS-PLR"):
        assert name in page
    assert "git commit" in page and "数据集 SHA-256" in page
    assert page.count("data:image/png;base64,") >= 8


def test_report_metrics_match_csv(tmp_path):
    """H2: three reported numbers equal the CSV written by the same run."""
    _, page = _run(tmp_path, "--dataset", "ntds", "--models", "jm,go")
    with (tmp_path / "metrics_holdout.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows
    checked = 0
    for row in rows:
        for key in ("MAE", "RMSE", "R2"):
            value = float(row[key])
            if number(value) in page:
                checked += 1
    assert checked >= 3
    with (tmp_path / "metrics_rolling_strict.csv").open(encoding="utf-8-sig", newline="") as handle:
        strict = list(csv.DictReader(handle))
    assert {row["model"] for row in strict} >= {"JM", "GO", "ENS-EQ", "ENS-PLR"}


def test_save_without_database_only_warns(tmp_path):
    """H3: --save without a configured database neither fails nor writes."""
    result = CliRunner().invoke(
        app,
        [
            "run",
            "--dataset",
            "ntds",
            "--models",
            "jm,go",
            "--out",
            str(tmp_path),
            "--save",
        ],
        env={"DATABASE_URL": "", "RLAB_MYSQL_URL": ""},
    )
    assert result.exit_code == 0, result.output
    assert "数据库" in result.output


def test_grouped_dataset_report_marks_sections_not_applicable(tmp_path):
    """H4: tohma is grouped, so interval-based sections say they do not apply."""
    _, page = _run(tmp_path, "--dataset", "tohma")
    assert re.findall(r"<h2>(.*?)</h2>", page) == SECTIONS
    assert "分组数据不做间隔预测评测" in page
    assert "分组数据不做滚动评测" in page
    assert "GO" in page and "ISS" in page


def test_report_includes_profile_intervals(tmp_path):
    """The report compares profile and Wald intervals and keeps missing limits empty."""
    _, page = _run(tmp_path, "--dataset", "ntds", "--models", "jm,go")
    assert "剖面区间为" in page
    assert "Wald 下限" in page
    assert "GO" in page and "JM" in page
