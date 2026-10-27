"""骨架冒烟测试：五层子包均可导入，命令行可运行。"""

import importlib

import pytest
from typer.testing import CliRunner

import reliabilitylab
from reliabilitylab.cli import app

LAYERS = [
    "data",
    "models",
    "solvers",
    "validation",
    "ensemble",
    "decision",
    "viz",
    "report",
    "numerics",
    "experiment",
    "cli",
]


@pytest.mark.parametrize("name", LAYERS)
def test_layer_importable(name: str) -> None:
    importlib.import_module(f"reliabilitylab.{name}")


def test_cli_version() -> None:
    result = CliRunner().invoke(app, ["version"])
    assert result.exit_code == 0
    assert reliabilitylab.__version__ in result.output
