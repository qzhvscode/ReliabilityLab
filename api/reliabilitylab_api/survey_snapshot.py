"""Decode the CLI-generated survey CSV for the read-only web view."""

import csv
import json
from dataclasses import fields
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from reliabilitylab.report.survey import NOTE, SurveyRow

_CONFIG_FIELDS = ("generated_at_utc", "models", "start_rule", "refit_every", "omitted")
_JSON_FIELDS = ("primary", "fit_statuses", "prediction_statuses", "excluded_coverage")
_NULLABLE_FIELDS = ("start", "best_model", "best_mae")


class SurveyOmission(BaseModel):
    """Model omitted from the survey and the reason for exclusion."""

    model: str
    reason: str


class SurveySnapshot(BaseModel):
    """Report generation settings and the computed per-dataset rows."""

    model_config = ConfigDict(allow_inf_nan=False)

    generated_at_utc: datetime
    models: list[str]
    start_rule: str
    refit_every: int
    omitted: list[SurveyOmission]
    note: str
    rows: list[SurveyRow]


def read_survey(path: Path) -> SurveySnapshot:
    """Read and validate the CLI CSV, raising ValueError for invalid snapshots."""
    row_fields = tuple(field.name for field in fields(SurveyRow))
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if set(reader.fieldnames or ()) != {*_CONFIG_FIELDS, *row_fields}:
            raise ValueError("Unexpected survey columns")
        records = list(reader)
    if not records:
        raise ValueError("Survey has no records")

    settings = {key: records[0][key] for key in _CONFIG_FIELDS}
    rows = []
    for record in records:
        if None in record or None in record.values():
            raise ValueError("Incomplete survey record")
        if any(record[key] != settings[key] for key in _CONFIG_FIELDS):
            raise ValueError("Inconsistent survey settings")
        row = {key: record[key] for key in row_fields}
        row.update({key: json.loads(record[key]) for key in _JSON_FIELDS})
        row.update({key: record[key] or None for key in _NULLABLE_FIELDS})
        rows.append(row)

    models = settings["models"]
    omitted = settings["omitted"]
    # The initial CLI draft stored these two fields as display text.
    if models.startswith("["):
        models = json.loads(models)
        omitted = json.loads(omitted)
    else:
        models = models.split(", ")
        omitted = [
            dict(zip(("model", "reason"), item.split("：", 1), strict=True))
            for item in omitted.split("；")
            if item
        ]
    return SurveySnapshot.model_validate(
        {**settings, "models": models, "omitted": omitted, "note": NOTE, "rows": rows}
    )
