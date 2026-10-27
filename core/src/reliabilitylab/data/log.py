"""JSON-serializable preprocessing audit trail."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class PreprocessLog:
    """Append-only record of read and preprocessing operations."""

    entries: list[dict[str, Any]] = field(default_factory=list)

    def record(self, step: str, **details: Any) -> None:
        """Append a named operation and JSON-serializable details."""
        if not step.strip():
            raise ValueError("step must be nonempty")
        self.entries.append({"step": step, **details})

    def to_json(self, path: str | Path | None = None) -> str:
        """Return JSON and optionally write it as UTF-8 to path."""
        result = json.dumps(self.entries, ensure_ascii=False, indent=2, allow_nan=False)
        if path is not None:
            Path(path).write_text(result, encoding="utf-8")
        return result
