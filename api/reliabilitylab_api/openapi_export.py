"""Generate ``docs/api/openapi.yaml`` from the FastAPI application.

Run ``python -m reliabilitylab_api.openapi_export`` after changing routes or
schemas; ``api/tests/test_api.py`` asserts the committed contract still matches.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from fastapi import FastAPI

from reliabilitylab_api.main import app

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "docs" / "api" / "openapi.yaml"


def render_openapi(application: FastAPI) -> str:
    """Serialize deterministically, breaking shared references before dumping."""
    schema = json.loads(json.dumps(application.openapi(), ensure_ascii=False))
    return yaml.safe_dump(
        schema,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
        width=100,
    )


def main() -> None:
    """Write the contract next to the implementation."""
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    with TARGET.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(render_openapi(app))
    print(f"已写入 {TARGET}")


if __name__ == "__main__":
    main()
