"""命令行入口：`rlab`。各子命令随任务卡逐步加入（如 `rlab data inspect`）。"""

import typer

from reliabilitylab import __version__

app = typer.Typer(help="ReliabilityLab 软件可靠性分析命令行工具", no_args_is_help=True)


@app.callback()
def main() -> None:
    """ReliabilityLab 软件可靠性分析命令行工具。"""


@app.command()
def version() -> None:
    """显示版本号。"""
    typer.echo(f"ReliabilityLab {__version__}")


if __name__ == "__main__":
    app()
