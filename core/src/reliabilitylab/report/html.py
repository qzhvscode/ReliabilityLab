"""Static HTML report: nine sections, figures embedded as base64, print friendly."""

from __future__ import annotations

import base64
import html
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from reliabilitylab.ensemble.audit import AuditReport, improvement
from reliabilitylab.report.pipeline import RunReport, fit_status, metric_row

APPROACH = {
    "A": "A 泄漏（测试段定权）",
    "B": "B 静态无泄漏（训练段验证尾段）",
    "C": "C 动态无泄漏（逐步滚动）",
}
METHOD = {"equal": "等权", "mse": "均方误差倒数", "var": "方差倒数", "plr": "序列似然比"}

STYLE = """
:root { color-scheme: light; }
body { font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Hiragino Sans GB",
       system-ui, sans-serif; margin: 0 auto; max-width: 1180px; padding: 24px 20px 60px;
       color: #1f2933; line-height: 1.65; background: #fff; }
h1 { font-size: 26px; margin: 0 0 4px; }
h2 { font-size: 20px; margin: 36px 0 10px; padding-bottom: 6px; border-bottom: 2px solid #e4e7eb; }
h3 { font-size: 16px; margin: 22px 0 8px; }
.lead { color: #52606d; margin: 0 0 8px; }
.meta { color: #7b8794; font-size: 13px; }
.scroll { overflow-x: auto; margin: 10px 0 16px; }
table { border-collapse: collapse; width: 100%; font-size: 13px; }
th, td { border: 1px solid #d9e2ec; padding: 5px 8px; text-align: right; white-space: nowrap; }
th { background: #f0f4f8; font-weight: 600; }
td.l, th.l { text-align: left; }
tr:nth-child(even) td { background: #fbfcfd; }
.note { background: #f7f9fb; border-left: 4px solid #9fb3c8; padding: 10px 14px; margin: 12px 0; }
.ok { color: #0b6b3a; }
.bad { color: #a12b2b; }
figure { margin: 16px 0; }
figure img { width: 100%; border: 1px solid #e4e7eb; }
figcaption { color: #7b8794; font-size: 12px; margin-top: 4px; }
code { background: #f0f4f8; padding: 1px 5px; border-radius: 3px; font-size: 12px; }
ul { margin: 6px 0 12px; padding-left: 22px; }
@media print { body { max-width: none; padding: 0; } h2 { page-break-after: avoid; }
  figure { page-break-inside: avoid; } .scroll { overflow: visible; } }
"""


def _esc(value: object) -> str:
    return html.escape(str(value))


def number(value: object, digits: int = 4) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        if value != value:  # NaN
            return "—"
        return f"{value:.{digits}g}"
    return str(value)


def _table(headers: list[str], rows: list[list[object]], left: tuple[int, ...] = (0,)) -> str:
    head = "".join(
        f'<th class="{"l" if index in left else ""}">{_esc(name)}</th>'
        for index, name in enumerate(headers)
    )
    body = []
    for row in rows:
        cells = "".join(
            f'<td class="{"l" if index in left else ""}">{number(value)}</td>'
            for index, value in enumerate(row)
        )
        body.append(f"<tr>{cells}</tr>")
    return (
        f'<div class="scroll"><table><thead><tr>{head}</tr></thead>'
        f"<tbody>{''.join(body)}</tbody></table></div>"
    )


def _figure(path: Path, caption: str) -> str:
    payload = base64.b64encode(path.read_bytes()).decode("ascii")
    return (
        f'<figure><img alt="{_esc(caption)}" src="data:image/png;base64,{payload}">'
        f"<figcaption>{_esc(caption)}</figcaption></figure>"
    )


def _figures(report: RunReport, key: str, captions: dict[str, str] | None = None) -> str:
    parts = []
    for path in report.figures.get(key, []):
        caption = (captions or {}).get(path.name, path.stem)
        parts.append(_figure(path, caption))
    return "".join(parts)


def _body_1(report: RunReport) -> str:
    data = report.data
    eda = report.eda
    meta = data.meta
    rows = [
        ["来源", meta.source],
        ["许可", meta.license],
        ["原始口径", meta.data_kind.value],
        ["单位", eda.unit],
        ["失效数", eda.n],
        ["删失", "是" if eda.censored else "否"],
        ["均值", eda.mean],
        ["中位数", eda.median],
        ["变异系数", eda.cv],
        ["异常值个数", eda.outlier_count],
        ["零间隔位置", "、".join(str(index) for index in eda.zero_indices) or "无"],
        ["可被 60 整除的比例", eda.divisible_by_60],
        ["备注", meta.notes or "无"],
    ]
    table = _table(["项目", "值"], rows)
    return f'<p class="lead">{_esc(meta.name)} · {_esc(eda.kind)}</p>{table}' + _figures(
        report, "eda"
    )


def _body_2(report: RunReport) -> str:
    verdict = report.eda.verdict
    advice = report.recommendation
    reasons = "".join(f"<li>{_esc(reason)}</li>" for reason in verdict.reasons)
    extra = []
    if verdict.peak_u is not None:
        extra.append(f"峰值 u = {number(verdict.peak_u)}（k = {number(verdict.peak_k)}）")
    if verdict.segment_u is not None:
        extra.append(f"峰后段 u = {number(verdict.segment_u)}")
    text = (
        f"<p>趋势判定：<strong>{_esc(verdict.category)}</strong>；"
        f"阈值 {number(verdict.threshold)}；推荐模型族："
        f"{_esc('、'.join(verdict.recommended_families)) or '未给出'}。</p>"
        + (f'<p class="meta">{_esc("；".join(extra))}</p>' if extra else "")
        + f"<ul>{reasons}</ul>"
    )
    laplace = report.eda.laplace
    values = [float(value) for value in laplace if value == value]
    if values:
        text += (
            '<p class="meta">Laplace 统计量：'
            f"共 {len(values)} 个有定义值，范围 {number(min(values))} ~ {number(max(values))}，"
            f"末值 {number(values[-1])}。</p>"
        )
    if advice is None:
        return text

    scope = "训练段" if advice.scope == "training_segment" else "全部数据（探索性）"
    confidence = {"high": "高", "medium": "中", "low": "低", "none": "无"}[advice.confidence]
    evidence = "".join(
        f"<li><strong>{_esc(step.step)} · {_esc(step.title)}</strong>"
        f"<div>{_esc(step.finding)}</div>"
        f'<div class="meta">结论：{_esc(step.conclusion)}</div></li>'
        for step in advice.evidence
    )
    recommended = [
        [item.model, "首选" if item.role == "primary" else "备选", "；".join(item.reasons)]
        for item in advice.recommended
    ]
    rejected = [[item.model, "；".join(item.reasons)] for item in advice.not_recommended]
    aic_rows = [[row.model, row.status, row.aic, row.log_lik] for row in advice.aic]
    notes = "".join(f"<li>{_esc(note)}</li>" for note in advice.notes)
    return (
        text + f'<p class="meta">推理范围：{_esc(scope)}，使用 {advice.n_used} 个观测；'
        f"置信度 <strong>{_esc(confidence)}</strong>。</p>"
        f"<ol>{evidence}</ol>"
        + "<h3>推荐</h3>"
        + _table(["模型", "角色", "理由"], recommended)
        + ("<h3>不推荐</h3>" + _table(["模型", "理由"], rejected) if rejected else "")
        + (
            "<h3>同族似然模型的 AIC（辅助证据，不是预测能力）</h3>"
            + _table(["模型", "状态", "AIC", "ln L"], aic_rows)
            if aic_rows
            else ""
        )
        + (f"<ul>{notes}</ul>" if notes else "")
    )


def _body_3(report: RunReport) -> str:
    rows = []
    for name in sorted(report.fits):
        fit = report.fits[name]
        params = "、".join(f"{key}={number(value)}" for key, value in (fit.params or {}).items())
        se = fit.std_err or {}
        se_text = "、".join(f"{number(value)}" for value in se.values()) if se else "—"
        rows.append(
            [
                name,
                fit_status(fit),
                params or "—",
                se_text,
                fit.log_lik,
                fit.aic,
                "；".join(fit.warnings) or "无",
            ]
        )
    return _table(
        ["模型", "状态", "参数", "标准误", "ln L", "AIC", "warnings"],
        rows,
    )


def _body_4(report: RunReport) -> str:
    if report.grouped or not report.holdout:
        return (
            '<div class="note">分组数据不做间隔预测评测：观测按区间分组，无法还原失效间隔，'
            "因此本节与滚动评测、组合模型、泄漏审计均不适用。</div>"
        )
    spec = report.holdout_spec
    total = spec.n_test if spec.n_test else 1

    def coverage(name: str) -> float:
        return report.holdout[name].metrics.n_used / total

    rows = []
    # Members that cover less than half the test segment go last: their MAE is a
    # score on a handful of points and must not head the table.
    for name, result in sorted(
        report.holdout.items(),
        key=lambda item: (
            item[1].metrics.n_used / total < 0.5,
            item[1].metrics.mae is None,
            item[1].metrics.mae or float("inf"),
        ),
    ):
        row = metric_row(result.metrics)
        rows.append(
            [
                name,
                fit_status(result.fit),
                row["MAE"],
                row["AE"],
                row["MSPE"],
                row["RMSE"],
                row["R²"],
                row["n_used"],
                f"{coverage(name):.2f}",
                row["n_missing"],
            ]
        )
    low = [name for name in report.holdout if coverage(name) < 0.5]
    low_note = (
        '<div class="note">覆盖率低于 50% 的模型排在表尾，其指标只代表少数测试点：'
        + _esc(
            "、".join(f"{name}（{report.holdout[name].metrics.n_used}/{total}）" for name in low)
        )
        + "。跨模型比较请看覆盖率。</div>"
        if low
        else ""
    )
    caption = (
        f"训练 {spec.n_train} / 测试 {spec.n_test}；口径：条件一步预测（"
        if spec.mode == "conditional"
        else "多步外推（"
    )
    return (
        f'<p class="meta">{_esc(caption)}{_esc(spec.mode)}）</p>'
        f"{low_note}"
        + _table(
            ["模型", "状态", "MAE", "AE", "MSPE", "RMSE", "R²", "n_used", "覆盖率", "缺预测"],
            rows,
        )
        + _figures(report, "holdout")
    )


def _body_5(report: RunReport) -> str:
    if report.grouped or report.board is None:
        return '<div class="note">分组数据不做滚动评测。</div>'
    board = report.board
    strict = [
        [name, board.ranks[name], *metric_row(metrics).values()]
        for name, metrics in sorted(
            board.common.items(),
            key=lambda item: (board.ranks[item[0]] is None, board.ranks[item[0]] or 10**6),
        )
    ]
    comparable = [
        [name, board.comparable_ranks[name], *metric_row(metrics).values()]
        for name, metrics in sorted(
            board.comparable.items(),
            key=lambda item: (
                board.comparable_ranks[item[0]] is None,
                board.comparable_ranks[item[0]] or 10**6,
            ),
        )
    ]
    headers = ["模型", "名次", "MAE", "AE", "MSPE", "RMSE", "R²", "n_used", "缺预测"]
    excluded = board.excluded
    excluded_text = (
        '<p class="meta">覆盖不足的模型：'
        + _esc("、".join(f"{name}（{coverage}）" for name, coverage in excluded.items()))
        + "。</p>"
        if excluded
        else '<p class="meta">没有覆盖不足的模型。</p>'
    )
    warning = f'<div class="note">{_esc(board.warning)}</div>' if board.warning else ""
    advice = report.recommendation
    posthoc = ""
    if advice is not None and advice.recommended:
        rows = []
        for item in advice.recommended:
            rank = board.ranks.get(item.model)
            metrics = board.common.get(item.model)
            rows.append(
                [
                    item.model,
                    "首选" if item.role == "primary" else "备选",
                    "未参与" if rank is None else rank,
                    "—" if metrics is None else metrics.mae,
                    "—" if metrics is None else metrics.r2,
                ]
            )
        posthoc = (
            "<h3>推荐与实际表现对照（事后检查，不参与选择）</h3>"
            + _table(["模型", "推荐角色", "严格层名次", "严格层 MAE", "R²"], rows)
            + '<p class="meta">这张表只用于事后核对推荐是否站得住，'
            "推荐本身在建模前完成、不使用测试段。</p>"
        )
    return (
        f'<p class="meta">起点 n₀ = {report.rolling_start}；严格共同点 {len(board.indices)} 个，'
        f"可比共同点 {len(board.comparable_indices)} 个。</p>"
        f"{warning}<h3>严格层（同点、所有模型参与）</h3>"
        + _table(headers, strict)
        + "<h3>可比层（覆盖率 ≥ 50% 的模型）</h3>"
        + _table(headers, comparable)
        + excluded_text
        + _figures(
            report,
            "rolling",
            {
                "rolling_forecasts.png": "滚动一步预测",
                "rolling_absolute_errors.png": "累计绝对误差（严格共同点）",
            },
        )
        + posthoc
    )


def _body_profile(report: RunReport) -> str:
    if not report.profiles:
        return '<div class="note">分组数据不做间隔似然剖面。</div>'
    rows = []
    for item in report.profiles:
        rows.append(
            [
                item.model,
                item.parameter,
                item.mle,
                item.interval.lower,
                item.interval.upper,
                item.wald_lower,
                item.wald_upper,
            ]
        )
    notes = "".join(
        f"<li>{_esc(item.model)} {_esc(item.parameter)}：{_esc(item.interval.note)}</li>"
        for item in report.profiles
        if item.interval.note
    )
    if report.surface is not None and report.surface.note:
        notes += f"<li>曲面：{_esc(report.surface.note)}</li>"
    return (
        '<p class="meta">剖面区间为 {θ : ℓ_p(θ) ≥ ℓ_max − 1.920729}；'
        "Wald 区间为 θ̂ ± 1.96·se，对称。上限不存在时留空并写明原因，"
        "不用搜索边界代替端点。</p>"
        + _table(["模型", "参数", "MLE", "剖面下限", "剖面上限", "Wald 下限", "Wald 上限"], rows)
        + (f"<ul>{notes}</ul>" if notes else "")
        + _figures(report, "profile")
    )


def _body_prequential(report: RunReport) -> str:
    if report.grouped or not report.prequential:
        return '<div class="note">分组数据不做间隔预测质量诊断。</div>'
    reference = report.prequential_reference
    rows = []
    steps = 0
    for row in report.prequential:
        final = report.plr_matrix.get((row.model, reference))
        steps = steps or row.log_lik_steps
        rows.append(
            [
                row.model,
                row.n,
                "无" if row.log_likelihood is None else row.log_likelihood,
                row.u_d,
                row.u_direction or "—",
                row.y_d,
                "—" if final is None else final,
            ]
        )
    basis = (
        f"对数似然和在 {steps} 个共同步上求和（各模型都有预测分布的步），可以横向比较；"
        if steps
        else ""
    )
    return (
        f'<p class="meta">u = F(x) 是一步预测分布在实测值处的取值；参考模型 {_esc(reference)}。'
        f"{_esc(basis)}没有预测分布的模型（GM11、BP、SVR）显示「无」，不是 0。"
        "PLR 终值为正表示该模型的预测密度好于参考模型。GO、ISS 的预测分布是亏损分布，"
        "u 不会超过 F(∞)，按原值使用；ARIMA 为正态近似。</p>"
        + _table(
            [
                "模型",
                "n",
                "对数似然和（共同步）",
                "u-plot D",
                "方向",
                "y-plot D",
                f"PLR vs {reference}",
            ],
            rows,
        )
        + _figures(report, "prequential")
    )


def _body_6(report: RunReport) -> str:
    if report.grouped or not report.ensembles:
        return '<div class="note">分组数据不做组合模型。</div>'
    rows = []
    notes = []
    board = report.board
    for name, result in report.ensembles.items():
        info = result.tuning.get("ensemble", {})
        # Same scoring points as section 5, otherwise the two tables show two MAEs
        # for the same combination and look contradictory.
        scored = board.common.get(name, result.metrics) if board else result.metrics
        row = metric_row(scored)
        rows.append(
            [
                name,
                METHOD.get(info.get("method", ""), info.get("method", "—")),
                row["MAE"],
                row["AE"],
                row["MSPE"],
                row["RMSE"],
                row["R²"],
                "、".join(info.get("members", [])) or "—",
                info.get("warmup", "—"),
            ]
        )
        if info.get("method") == "plr" and info.get("plr_excluded"):
            notes.append(f"{name} 未参与 PLR：" + "、".join(info["plr_excluded"]))
        if info.get("n_steps_partial"):
            notes.append(f"{name} 有 {info['n_steps_partial']} 步为部分成员参与")
    note = f'<p class="meta">{_esc("；".join(notes))}。</p>' if notes else ""
    return (
        '<p class="meta">权重只用第 i 步之前的信息；前 warmup 步用等权。'
        "指标口径与第 5 节一致（严格共同点），不是各组合在自己全部点上的成绩；"
        "后者见 metrics_rolling_strict.csv 与逐点 CSV。</p>"
        + _table(["组合", "权重方法", "MAE", "AE", "MSPE", "RMSE", "R²", "成员", "warmup"], rows)
        + note
    )


def _body_7(report: RunReport) -> str:
    if report.grouped or report.audit is None:
        return '<div class="note">分组数据不做泄漏审计。</div>'
    audit: AuditReport = report.audit
    best_name, best = audit.best_single()
    rows = []
    for row in audit.rows:
        row_metrics = metric_row(row.metrics)
        rows.append(
            [
                APPROACH.get(row.approach, row.approach),
                METHOD.get(row.method, row.method),
                row_metrics["MAE"],
                row_metrics["AE"],
                row_metrics["MSPE"],
                row_metrics["RMSE"],
                row_metrics["R²"],
                "；".join(f"{name}={number(value, 3)}" for name, value in row.weights) or row.note,
            ]
        )
    gains = []
    for method in audit.spec.methods:
        leaky = audit.row("A", method).metrics
        if leaky.mae is None:
            continue
        honest_b = audit.row("B", method).metrics
        honest_c = audit.row("C", method).metrics
        gains.append(
            [
                METHOD.get(method, method),
                leaky.mae,
                honest_b.mae,
                honest_c.mae,
                improvement(leaky, best),
                improvement(honest_b, best),
                improvement(honest_c, best),
            ]
        )
    coverage_rows = [
        [name, metrics.n_used, audit.spec.n_test, f"{audit.coverage(name) or 0:.2f}"]
        for name, metrics in sorted(
            audit.single.items(), key=lambda item: -(audit.coverage(item[0]) or 0)
        )
    ]
    return (
        f'<p class="meta">同一组成员、同一测试段；最优单模型 {_esc(best_name)}'
        f"（覆盖率 {audit.coverage(best_name) or 0:.2f}，MAE {number(best.mae)}）。"
        f"验证尾段 {audit.spec.resolved_tail()} 个点。</p>"
        '<p class="meta">最优单模型只在覆盖率 ≥ 50% 的成员里选：覆盖率低的成员只在少数点上'
        "有预测，其 MAE 不能当作基准。</p>"
        + _table(["做法", "权重方法", "MAE", "AE", "MSPE", "RMSE", "R²", "末步权重"], rows)
        + "<h3>成员有效点数</h3>"
        + _table(["模型", "有效点", "测试段", "覆盖率"], coverage_rows)
        + "<h3>相对最优单模型的 MAE 改进</h3>"
        + _table(
            ["权重方法", "MAE(A)", "MAE(B)", "MAE(C)", "impr(A)", "impr(B)", "impr(C)"],
            gains,
        )
        + '<p class="meta">impr 为正表示优于最优单模型；A 只用测试段真值定权，'
        "B、C 不使用测试段。</p>"
    )


def _body_8(report: RunReport) -> str:
    if report.grouped:
        return '<div class="note">分组数据不做残差检验。</div>'
    rows = []
    for name, test in sorted(report.residuals.items()):
        rows.append(
            [
                name,
                test.n,
                test.mean,
                test.std,
                test.skewness,
                test.ljung_box_p,
                test.ljung_box_lag,
                test.runs_z,
                test.note or "—",
            ]
        )
    return (
        '<p class="meta">残差 = 实测 − 点预测；Ljung–Box 滞后 min(10, n/5)；'
        "有效点少于 10 个时只给描述统计。</p>"
        + _table(
            ["模型", "n", "均值", "标准差", "偏度", "Ljung–Box p", "滞后", "游程 Z", "说明"],
            rows,
        )
        + _figures(report, "accuracy", {"accuracy_bars.png": "多模型精度对比（严格层排名）"})
        + _figures(report, "residuals", {"residual_distributions.png": "残差分布与正态 Q–Q"})
    )


def _body_conclusion(report: RunReport) -> str:
    if report.grouped:
        return '<div class="note">分组数据没有失效时刻，不出结论卡。</div>'
    if not report.conclusions:
        return '<div class="note">H2 没有给出拟合成功的首选经典模型，本次未生成结论卡。</div>'
    parts = [
        '<p class="meta">默认任务时长 Δ 取失效间隔的中位数 '
        f"{number(report.conclusion_mission)}；目标可靠度 R* = 0.9。"
        "结论卡基于全部观测数据，不参与评测排名。</p>"
    ]
    for card in report.conclusions:
        rows = []
        for item in card.quantities:
            delta = (
                "—" if item.delta is None else f"{number(item.delta[0])} – {number(item.delta[1])}"
            )
            boot = (
                "—"
                if item.bootstrap is None
                else f"{number(item.bootstrap[0])} – {number(item.bootstrap[1])}"
            )
            rows.append([item.label, item.unit, item.value, delta, boot, item.note or "—"])
        summary = (
            f"n = {card.n}；T = {number(card.end_time)}；"
            f"删失 {'是' if card.censored else '否'}；bootstrap B = {card.bootstrap_b}，"
            f"失败 {card.bootstrap_failed}，种子 {card.seed}，"
            f"用时 {card.bootstrap_elapsed_s:.1f} 秒"
        )
        parts.append(f"<h3>{_esc(card.model)}</h3>")
        parts.append(f'<p class="meta">{summary}</p>')
        parts.append(_table(["量", "单位", "点估计", "delta 95%", "bootstrap 95%", "说明"], rows))
        if card.warnings:
            parts.append(
                '<p class="meta">' + "；".join(_esc(item) for item in card.warnings) + "</p>"
            )
    return "".join(parts)


def _body_9(report: RunReport) -> str:
    versions = report.versions()
    rows = [
        ["git commit", report.commit or "不可用（非 git 工作区）"],
        ["数据集 SHA-256", report.dataset_sha256],
        ["随机种子", report.spec.seed],
        ["命令行", " ".join(sys.argv)],
        ["运行时间（秒）", round(report.seconds, 2)],
        ["输出目录", str(Path(report.spec.out).resolve())],
        [
            "数据库",
            report.database + (f"（experiment_id={report.saved_id}）" if report.saved_id else ""),
        ],
        ["生成时间", datetime.now(UTC).isoformat(timespec="seconds")],
    ]
    rows += [[f"依赖 {name}", versions[name]] for name in versions]
    return _table(["项目", "值"], rows)


@dataclass(frozen=True)
class Section:
    """One numbered report section."""

    key: str
    title: str
    build: Callable[[RunReport], str]


SECTIONS: tuple[Section, ...] = (
    Section("data", "数据", _body_1),
    Section("trend", "趋势与模型选择依据", _body_2),
    Section("models", "模型与参数", _body_3),
    Section("holdout", "留出评测", _body_4),
    Section("h1", "H1 滚动评测", _body_5),
    Section("prequential", "预测质量诊断（H3）", _body_prequential),
    Section("ensemble", "组合模型", _body_6),
    Section("audit", "泄漏审计", _body_7),
    Section("residual", "残差检验", _body_8),
    Section("profile", "似然曲面与剖面区间", _body_profile),
    Section("conclusion", "可靠性结论卡（H4）", _body_conclusion),
    Section("repro", "可复现信息", _body_9),
)


def section_index(key: str) -> int:
    """1-based number of a section, so text references survive inserted sections."""
    for index, section in enumerate(SECTIONS, 1):
        if section.key == key:
            return index
    raise KeyError(key)


def render(report: RunReport) -> str:
    """Render the whole report; every number comes from ``report``."""
    title = f"{report.data.meta.name} 可靠性评测报告"
    body = "".join(
        f"<h2>{index} {_esc(section.title)}</h2>" + section.build(report)
        for index, section in enumerate(SECTIONS, 1)
    )
    return (
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
        f"<title>{_esc(title)}</title><style>{STYLE}</style></head><body>"
        f"<h1>{_esc(title)}</h1>"
        f'<p class="meta">数据集 {_esc(report.spec.dataset)} · '
        f"commit {_esc((report.commit or '—')[:12])} · "
        f"模型 {len(report.fits)} 个</p>"
        f"{body}</body></html>"
    )


def write(report: RunReport, path: Path) -> Path:
    """Write ``report.html`` (single file, offline readable)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(report), encoding="utf-8")
    return path
