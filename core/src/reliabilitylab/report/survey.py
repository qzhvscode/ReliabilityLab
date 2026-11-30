"""Describe rolling performance on the built-in event datasets."""

from __future__ import annotations

import csv
import io
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass, fields
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from reliabilitylab.data.contracts import EventData
from reliabilitylab.data.eda import summarize
from reliabilitylab.data.registry import dataset_sha256, list_datasets, load_dataset
from reliabilitylab.decision.insights import TIE
from reliabilitylab.experiment import ExperimentSpec, run_experiment
from reliabilitylab.validation.recommend import recommend, training_slice
from reliabilitylab.validation.rolling import RollingSpec

MODELS = ("jm", "go", "mo", "iss", "arima", "gm11")
REFIT_EVERY = 20
OMITTED = {"BP": "避免全量数据集重复神经网络拟合", "SVR": "避免全量数据集反复核回归拟合"}
NOTE = "这些数据集是本项目样本。数据集数量有限，结果为描述性对照，不能推断因果。"
START_RULE = "min(max(ceil(n/2), 20), n-1)"


@dataclass(frozen=True)
class SurveyRow:
    """Rolling comparison and status totals for one event dataset."""

    dataset: str
    n: int
    unit: str
    trend: str
    primary: tuple[str, ...]
    start: int | None
    comparable_n: int
    best_model: str | None
    best_mae: float | None
    fit_statuses: dict[str, dict[str, int]]
    prediction_statuses: dict[str, dict[str, int]]
    excluded_coverage: dict[str, float]
    warning: str


def survey_row(dataset: str, data: EventData) -> SurveyRow:
    """Reuse the rolling board and recommend from the initial training prefix."""
    trend = summarize(data).verdict.category.value
    if data.n < 2:
        return SurveyRow(
            dataset,
            data.n,
            data.unit,
            trend,
            (),
            None,
            0,
            None,
            None,
            {},
            {},
            {},
            "观测不足以切分滚动窗口",
        )
    start = min(max(math.ceil(data.n / 2), 20), data.n - 1)
    initial = training_slice(data, start)
    advice = recommend(initial, scope="training_segment")
    primary = tuple(item.model for item in advice.recommended if item.role == "primary")
    experiment = run_experiment(
        ExperimentSpec(dataset, MODELS, "rolling", rolling=RollingSpec(start, REFIT_EVERY)),
        data=data,
        sha256=dataset_sha256(dataset),
    )
    board = experiment.common
    assert board is not None
    comparable_maes = {
        name: metrics.mae
        for name, metrics in board.comparable.items()
        if board.comparable_ranks[name] is not None
        and metrics.mae is not None
        and math.isfinite(metrics.mae)
    }
    best_mae = min(comparable_maes.values(), default=None)
    leaders = (
        # Keep display order stable when numerical differences swap tied models.
        sorted(
            (name for name, mae in comparable_maes.items() if mae <= best_mae * (1 + TIE)),
            reverse=True,
        )
        if best_mae is not None
        else []
    )
    winner = "、".join(leaders) + (" 并列" if len(leaders) > 1 else "") if leaders else None
    fits = {}
    forecasts = {}
    for model, result in experiment.results.items():
        fits[model] = dict(Counter(p.fit_status.value for p in result.points if p.refitted))
        forecasts[model] = dict(Counter(p.forecast.status.value for p in result.points))
    return SurveyRow(
        dataset,
        data.n,
        data.unit,
        trend,
        primary,
        start,
        len(board.comparable_indices),
        winner,
        best_mae,
        fits,
        forecasts,
        board.excluded,
        board.warning,
    )


def write_survey(out: Path) -> tuple[Path, Path]:
    """Generate and publish the CSV and standalone HTML for built-in event data."""
    rows = []
    for name in list_datasets():
        data = load_dataset(name)
        if isinstance(data, EventData):
            rows.append(survey_row(name, data))

    generated = datetime.now(UTC).isoformat(timespec="seconds")
    models = ", ".join(model.upper() for model in MODELS)
    excluded = "；".join(f"{model}：{reason}" for model, reason in OMITTED.items())
    config = {
        "generated_at_utc": generated,
        "models": json.dumps([model.upper() for model in MODELS], ensure_ascii=False),
        "start_rule": START_RULE,
        "refit_every": REFIT_EVERY,
        "omitted": json.dumps(
            [{"model": model, "reason": reason} for model, reason in OMITTED.items()],
            ensure_ascii=False,
        ),
    }
    result_keys = [f.name for f in fields(SurveyRow)]
    csv_output = io.StringIO(newline="")
    writer = csv.DictWriter(csv_output, fieldnames=[*config, *result_keys])
    writer.writeheader()
    html_rows = []
    for row in rows:
        values = {
            key: json.dumps(value, ensure_ascii=False)
            if isinstance(value, (tuple, dict))
            else value
            for key, value in asdict(row).items()
        }
        writer.writerow({**config, **values})
        cells = "".join(
            f"<td>{escape(str(values[key])) if values[key] is not None else '—'}</td>"
            for key in result_keys
        )
        html_rows.append(f"<tr>{cells}</tr>")
    heads = (
        "数据集",
        "观测数",
        "单位",
        "全数据趋势",
        "初始训练段首选",
        "滚动起点",
        "可比点数",
        "MAE 首位",
        "共同点 MAE",
        "拟合状态（重拟合次数）",
        "逐点预测状态",
        "低覆盖率模型",
        "说明",
    )
    header = "".join(f"<th scope='col'>{label}</th>" for label in heads)
    html = (
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
        "<title>多数据集滚动评测</title>"
        "<style>body{font-family:system-ui;margin:2rem}table{border-collapse:collapse}"
        "td,th{border:1px solid #bbb;padding:.4rem;text-align:left;vertical-align:top}"
        "th{background:#eee}.table{overflow:auto}</style></head><body>"
        "<h1>多数据集滚动评测</h1>"
        f"<p>生成时间（UTC）{escape(generated)}。模型 {escape(models)}。"
        f"起点规则 {escape(START_RULE)}。每 {REFIT_EVERY} 步计划重拟合，"
        "尚无可用拟合时也重拟合。</p>"
        f"<p>未纳入模型及原因 {escape(excluded)}。所有模型均使用默认参数，不调参。</p>"
        f"<p>共 {len(rows)} 个内置事件数据集。{escape(NOTE)} 同一数据集按可比层 MAE 比较，"
        f"比最小 MAE 高不超过 {TIE:.1%} 的模型并列首位。</p>"
        f"<div class='table'><table><thead><tr>{header}</tr></thead>"
        f"<tbody>{''.join(html_rows)}</tbody></table></div></body></html>"
    )
    out.mkdir(parents=True, exist_ok=True)
    csv_path, html_path = out / "survey.csv", out / "index.html"
    with TemporaryDirectory(dir=out) as scratch:
        temp_csv, temp_html = Path(scratch) / csv_path.name, Path(scratch) / html_path.name
        temp_csv.write_bytes(csv_output.getvalue().encode("utf-8-sig"))
        temp_html.write_text(html, encoding="utf-8")
        temp_html.replace(html_path)
        temp_csv.replace(csv_path)
    return csv_path, html_path
