"""Q6: sys1 prequential diagnostics for the five probabilistic models."""

import pytest
from typer.testing import CliRunner

from reliabilitylab.cli import app


@pytest.mark.slow
def test_sys1_prequential_table(tmp_path):
    result = CliRunner().invoke(
        app,
        [
            "diagnose",
            "sys1",
            "--start",
            "68",
            "--models",
            "jm,go,mo,iss,arima",
            "--ref",
            "GO",
            "--out",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    for model in ("JM", "GO", "MO", "ISS", "ARIMA"):
        assert model in result.output
    assert "偏乐观" in result.output or "偏悲观" in result.output
    assert (tmp_path / "plr.png").exists()
    assert (tmp_path / "uplot_go.png").exists()
