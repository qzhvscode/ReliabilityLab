"""H5: the full sys1 report (with tuning) finishes inside three minutes."""

import time

import pytest
from typer.testing import CliRunner

from reliabilitylab.cli import app

BUDGET_SECONDS = 180.0


@pytest.mark.slow
def test_sys1_full_report_within_budget(tmp_path):
    started = time.perf_counter()
    result = CliRunner().invoke(app, ["run", "--dataset", "sys1", "--tune", "--out", str(tmp_path)])
    elapsed = time.perf_counter() - started
    assert result.exit_code == 0, result.output
    assert elapsed < BUDGET_SECONDS, f"sys1 report took {elapsed:.1f}s"
    page = (tmp_path / "report.html").read_text(encoding="utf-8")
    for heading in ("5 H1 滚动评测", "6 预测质量诊断（H3）", "8 泄漏审计"):
        assert heading in page
    for heading in ("10 似然曲面与剖面区间", "11 可靠性结论卡（H4）"):
        assert heading in page
    for name in ("ENS-EQ", "ENS-MSE", "ENS-VAR", "ENS-PLR"):
        assert name in page
    assert "A 泄漏（测试段定权）" in page
