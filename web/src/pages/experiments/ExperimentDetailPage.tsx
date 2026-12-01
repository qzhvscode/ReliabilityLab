import { ChartAnnotations, TalkDownload } from '../../components/common/ChartAnnotations';
import { AssistantPanel } from './AssistantPanel';
/**
 * 实验详情页面 (/experiments/:id)
 * 包含：实验状态徽标解释、参数表（含标色与警告）、指标表（按口径切换）、累计拟合图与预测对比图
 * 严格红线：空值显式标注“无”，非 OK 点不得画入数值序列，严禁在前端计算科学指标
 */

import React, { useState, useMemo } from 'react';
import { useParams, Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import { EChart } from '../../components/common/EChart';
import { formatScientific } from '../../utils/format';
import type { EChartsOption } from 'echarts';
import type { PredictionOut } from '../../types/api';
import { Term } from '../../components/common/Term';

const STATUS_EXPLANATIONS: Record<
  string,
  { label: string; badgeClass: string; desc: string }
> = {
  ok: {
    label: '全部点都有预测 (OK)',
    badgeClass: 'badge-olive',
    desc: '所有模型在全部评测点上都给出了预测。',
  },
  ok_with_missing: {
    label: '存在缺失预测 (OK with missing)',
    badgeClass: 'badge-amber',
    desc: '没有程序失败，但有模型在部分或全部点上不给出预测（例如参数不可辨识、没有有限中位数、错误已耗尽）。各模型的状态与原因见下表。',
  },
  partial_failure: {
    label: '存在程序失败 (Partial failure)',
    badgeClass: 'badge-rubric',
    desc: '至少有一次拟合或预测的状态为 FAILED；失败已隔离，不影响其他模型。',
  },
};

export const ExperimentDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const [bundleError, setBundleError] = useState<string>();
  const [downloading, setDownloading] = useState(false);
  const [metricScope, setMetricScope] = useState<'all' | 'common' | 'comparable'>('all');

  // 获取实验详情
  const {
    data: experiment,
    isLoading: isExpLoading,
    error: expError,
  } = useQuery({
    queryKey: ['experiment-detail', id],
    queryFn: () => api.getExperimentDetail(id!),
    enabled: !!id,
  });

  // 获取对应数据集观测（用于拟合图中的实际观测阶梯）
  const { data: observations } = useQuery({
    queryKey: ['dataset-observations', experiment?.dataset],
    queryFn: () => api.getDatasetObservations(experiment!.dataset),
    enabled: !!experiment?.dataset,
  });

  // 获取逐点预测记录
  const {
    data: predictions,
    isLoading: isPredLoading,
  } = useQuery({
    queryKey: ['experiment-predictions', id],
    queryFn: () => api.getExperimentPredictions(id!),
    enabled: !!id,
  });

  // 1. 累计失效拟合图
  const cumulativeFitChartOption = useMemo<EChartsOption>(() => {
    if (!experiment || !observations) return {};

    const seriesList: Array<Record<string, unknown>> = [];
    const legendData: string[] = ['实际观测阶梯'];

    // 实测实线阶梯
    const actualPoints: [number, number][] = [[0, 0]];
    if (observations.events) {
      observations.events.forEach((e) => actualPoints.push([e.time, e.index]));
    } else if (observations.groups) {
      let cum = 0;
      observations.groups.forEach((g) => {
        cum += g.count;
        actualPoints.push([g.t_end, cum]);
      });
    }

    seriesList.push({
      name: '实际观测阶梯',
      type: 'line',
      step: 'end',
      data: actualPoints,
      lineStyle: { color: '#33281B', width: 2 },
      itemStyle: { color: '#33281B' },
      symbol: 'none',
      z: 2,
    });

    // 各模型虚线拟合均值曲线
    const modelColors = ['#8C2B1D', '#2D4A6E', '#5A6B28', '#9A5816', '#6B2D5C'];
    let colorIdx = 0;

    experiment.runs?.forEach((run) => {
      // 严格红线：curve 为 null 的模型不画！
      if (run.curve && run.curve.t && run.curve.m) {
        const modelName = `${run.model.toUpperCase()} 拟合`;
        legendData.push(modelName);
        const curvePoints = run.curve.t.map((tVal, idx) => [tVal, run.curve!.m[idx]]);
        const color = modelColors[colorIdx % modelColors.length];
        colorIdx++;

        seriesList.push({
          name: modelName,
          type: 'line',
          data: curvePoints,
          lineStyle: { color, width: 2, type: 'dashed' },
          itemStyle: { color },
          symbol: 'none',
          z: 3,
        });
      }
    });

    return {
      tooltip: {
        trigger: 'axis',
      },
      legend: {
        data: legendData,
        top: 4,
        right: 10,
        type: 'scroll',
        textStyle: { fontSize: 12 },
      },
      grid: { left: 65, right: 30, bottom: 45, top: 56 },
      xAxis: {
        type: 'value',
        name: `时间 (${observations.unit})`,
        nameLocation: 'middle',
        nameGap: 26,
      },
      yAxis: {
        type: 'value',
        name: '累计失效数 m(t)',
      },
      series: seriesList,
    };
  }, [experiment, observations]);

  // 2. 失效间隔预测对比图
  const predictionComparisonChartOption = useMemo<EChartsOption>(() => {
    if (!predictions || predictions.length === 0 || !experiment) return {};

    // 提取唯一的预测序号
    const indices = Array.from(new Set(predictions.map((p) => p.index))).sort(
      (a, b) => a - b
    );

    // 实际观测值序列
    const actualMap = new Map<number, number>();
    predictions.forEach((p) => actualMap.set(p.index, p.actual));
    const actualData = indices.map((idx) => actualMap.get(idx) ?? null);

    const seriesList: Array<Record<string, unknown>> = [];
    const legendData: string[] = ['实测间隔'];

    seriesList.push({
      name: '实测间隔',
      type: 'line',
      data: indices.map((idx, i) => [idx, actualData[i]]),
      lineStyle: { color: '#33281B', width: 2 },
      itemStyle: { color: '#33281B' },
      symbol: 'circle',
      symbolSize: 5,
      z: 2,
    });

    // 按模型组织预测点
    const modelMap = new Map<string, PredictionOut[]>();
    predictions.forEach((p) => {
      const list = modelMap.get(p.model) || [];
      list.push(p);
      modelMap.set(p.model, list);
    });

    const modelColors = ['#8C2B1D', '#2D4A6E', '#5A6B28', '#9A5816'];
    let cIdx = 0;

    modelMap.forEach((preds, modelKey) => {
      // 从后端返回的 metrics 中提取 RMSE，不在前端计算！
      const run = experiment.runs?.find((r) => r.model === modelKey);
      const rmseVal = run?.metrics?.[metricScope]?.rmse?.value;
      const rmseStr = rmseVal != null ? ` RMSE=${formatScientific(rmseVal)}` : '';
      const legendName = `${modelKey.toUpperCase()}${rmseStr}`;
      legendData.push(legendName);

      const color = modelColors[cIdx % modelColors.length];
      cIdx++;

      // 严格红线 M4：非 OK 的点（如 no_finite_median）不得将数值画入序列，值为 null
      const validPoints: Array<[number, number | null]> = [];
      const abnormalPoints: Array<Record<string, unknown>> = [];

      preds.forEach((p) => {
        if (p.status === 'ok') {
          validPoints.push([p.index, p.point]);
        } else {
          // 不画数值，记录异常标记
          validPoints.push([p.index, null]);
          abnormalPoints.push({
            name: `${modelKey.toUpperCase()} 异常点`,
            coord: [p.index, 0],
            value: `${p.status}: ${p.reason}`,
            itemStyle: { color: '#8C2B1D' },
          });
        }
      });

      seriesList.push({
        name: legendName,
        type: 'line',
        data: validPoints,
        lineStyle: { color, width: 2, type: 'dashed' },
        itemStyle: { color },
        symbol: 'circle',
        symbolSize: 4,
        z: 3,
        markPoint: {
          data: abnormalPoints,
          symbol: 'pin',
          symbolSize: 26,
          label: {
            show: true,
            formatter: '!',
            color: '#FFFFFF',
            fontWeight: 'bold',
            fontSize: 11,
          },
        },
      });
    });

    return {
      tooltip: {
        trigger: 'item',
        formatter: (params: unknown) => {
          const p = params as {
            componentType?: string;
            seriesName?: string;
            data?: [number, number | null] | { coord: [number, number]; value: string };
          };
          if (p.componentType === 'markPoint') {
            const mpData = p.data as { coord: [number, number]; value: string };
            return `<div style="font-size:12.5px; line-height:1.6;">
              <b style="color:#8C2B1D;">◆ 预测点无解 / 异常</b><br/>
              <b>序号：</b>第 ${mpData.coord[0]} 次失效<br/>
              <b>原因：</b>${mpData.value}
            </div>`;
          }
          const pt = p.data as [number, number | null];
          if (!pt || pt[1] == null) return `${p.seriesName}<br/>序号 ${pt?.[0]}: 预测无有限数值`;
          return `${p.seriesName}<br/>序号 ${pt[0]}: ${formatScientific(pt[1])}`;
        },
      },
      legend: {
        data: legendData,
        top: 4,
        right: 10,
        type: 'scroll',
        textStyle: { fontSize: 12 },
      },
      grid: { left: 65, right: 35, bottom: 45, top: 56 },
      xAxis: {
        type: 'value',
        name: '失效序号',
        nameLocation: 'middle',
        nameGap: 26,
        scale: true,
      },
      yAxis: {
        type: 'value',
        name: experiment.spec.evaluation_target === 'interval_failure_count' ? '分组失效数' : '失效间隔时长',
      },
      series: seriesList,
    };
  }, [predictions, experiment, metricScope]);

  if (isExpLoading) {
    return (
      <div className="parch-card" style={{ textAlign: 'center', padding: '60px' }}>
        <span>正在读取实验与评测记录...</span>
      </div>
    );
  }

  if (expError || !experiment) {
    return (
      <div className="pitfall" role="alert">
        <div className="pitfall-title">实验未找到或读取失败</div>
        <div>{(expError as Error)?.message || '无法获取该实验数据'}</div>
        <div style={{ marginTop: '12px' }}>
          <Link to="/experiments" className="btn btn-sm">
            ← 返回实验列表
          </Link>
        </div>
      </div>
    );
  }

  const chosen = experiment.spec.selection;
  const grouped = experiment.spec.evaluation_target === 'interval_failure_count';
  const statusMeta = STATUS_EXPLANATIONS[experiment.status] || {
    label: experiment.status,
    badgeClass: 'badge',
    desc: '未知状态码',
  };

  return (
    <div className="experiment-detail-page">
      {/* 头部信息 */}
      <header className="page-header">
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <Link to="/experiments" style={{ fontSize: '13px', color: 'var(--ink-soft)' }}>
            实验列表
          </Link>
          <span style={{ color: 'var(--rule)' }}>/</span>
          <span style={{ fontSize: '13px', color: 'var(--rubric)' }}>实验 #{experiment.id}</span>
        </div>

        <div className="page-title">
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
            <span>实验 #{experiment.id} · {experiment.dataset} ({experiment.mode})</span>
            <span className={`badge ${statusMeta.badgeClass}`} data-testid="experiment-status-badge">
              {statusMeta.label}
            </span>
          </div>

          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
            <Link to={`/experiments/${experiment.id}/compare`} className="btn btn-sm">
              模型对比 →
            </Link>
            <button className="btn btn-sm" type="button" disabled={downloading} onClick={async () => {
              setBundleError(undefined);
              setDownloading(true);
              try {
                await api.downloadExperimentBundle(experiment.id);
              } catch (error) {
                setBundleError(error instanceof Error ? error.message : '下载失败');
              } finally {
                setDownloading(false);
              }
            }}>{downloading ? '正在下载…' : '下载可复现包'}</button>
            <TalkDownload target={{ experiment: String(experiment.id) }} />
            {!grouped && <Link to={`/diagnose?experiment_id=${experiment.id}`} className="btn btn-sm">
              序贯诊断 →
            </Link>}
            <Link to={`/datasets/${encodeURIComponent(experiment.dataset)}`} className="btn btn-sm">
              查看数据集 →
            </Link>
            <Link to="/modeling" className="btn btn-primary btn-sm">
              新建实验 ＋
            </Link>
          </div>
        </div>
        <div className="ornament">
          <span />
        </div>
      </header>

      {bundleError && <p role="alert">{bundleError}</p>}
      {chosen != null && <p className="info-callout">选定之后的评估 · {grouped ? '预测每个分组的失效数' : '预测失效间隔'}</p>}
      {/* 实验状态说明卡片 */}
      <section className="decree-card" style={{ marginBottom: '24px' }}>
        <div style={{ fontSize: '14.5px', fontWeight: 700, color: 'var(--rubric)' }}>
          ◆ 实验状态审计：{statusMeta.label}
        </div>
        <div style={{ fontSize: '13.5px', color: 'var(--ink)' }}>{statusMeta.desc}</div>
        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            gap: '16px 24px',
            fontSize: '12.5px',
            color: 'var(--ink-soft)',
            borderTop: '1px dotted var(--rule)',
            paddingTop: '8px',
          }}
        >
          <div>
            评测模式：<b>{experiment.mode === 'holdout' ? '时间顺序留出 (Holdout)' : '滚动一步评测 (Rolling)'}</b>
          </div>
          <div>
            随机种子：<b className="font-mono">{experiment.seed}</b>
          </div>
          <div>
            代码版本：<b className="font-mono">{experiment.git_commit || '无'}</b>
          </div>
          <div>
            完成时刻：<span className="font-mono">{experiment.finished_at}</span>
          </div>
        </div>
      </section>

      {/* 1. 参数表 (整行标色高亮非 OK 状态) */}
      <section style={{ marginBottom: '32px' }}>
        <h3 className="section-title">
          <span className="n">壹</span> 模型估计参数与求解状态表
        </h3>

        <div className="table-wrap">
          <table className="academic-table" data-testid="parameters-table">
            <thead>
              <tr>
                <th>模型</th>
                <th>收敛状态</th>
                <th>估计参数 (± 标准误)</th>
                <th className="text-right">最大对数似然 (ln L)</th>
                <th className="text-right">赤池信息量 (AIC)<Term k="aic" /></th>
                <th className="text-right">耗时 (s)</th>
                <th>求解器</th>
                <th>求解告警与异常原因</th>
              </tr>
            </thead>
            <tbody>
              {experiment.runs?.map((run) => {
                const isFailed = run.status?.toUpperCase() !== 'OK';
                // 格式化参数及标准误
                const paramEntries = Object.entries(run.params || {}).map(([pName, pVal]) => {
                  if (pVal == null) return `${pName}: 无`;
                  const se = run.std_err?.[pName];
                  const seStr = se != null ? ` (±${formatScientific(se)})` : '';
                  return `${pName}=${typeof pVal === 'number' ? formatScientific(pVal) : pVal}${seStr}`;
                });

                return (
                  <tr
                    key={run.model}
                    style={{
                      background: isFailed ? 'var(--wash)' : undefined,
                      borderLeft: isFailed ? '4px solid var(--rubric)' : undefined,
                    }}
                    data-testid={`param-row-${run.model}`}
                  >
                    <td className="font-mono" style={{ fontWeight: 700 }}>
                      {run.model.toUpperCase()}
                    </td>
                    <td>
                      <span className={`badge ${isFailed ? 'badge-rubric' : 'badge-olive'}`}>
                        {run.status}
                      </span>
                    </td>
                    <td className="font-mono" style={{ fontSize: '13px' }}>
                      {paramEntries.length > 0 ? (
                        paramEntries.join(', ')
                      ) : (
                        <span className="null-text">无</span>
                      )}
                    </td>
                    <td className="text-right font-mono">
                      {run.log_lik != null ? formatScientific(run.log_lik) : <span className="null-text">无</span>}
                    </td>
                    <td className="text-right font-mono">
                      {run.aic != null ? formatScientific(run.aic) : <span className="null-text">无</span>}
                    </td>
                    <td className="text-right font-mono">
                      {run.elapsed_s != null ? `${formatScientific(run.elapsed_s)}s` : <span className="null-text">无</span>}
                    </td>
                    <td className="font-mono" style={{ fontSize: '12px' }}>
                      {run.solver || '—'}
                    </td>
                    <td style={{ color: isFailed ? 'var(--rubric)' : 'var(--ink-soft)', fontSize: '12.5px' }}>
                      {run.warnings && run.warnings.length > 0
                        ? run.warnings.join('；')
                        : '—'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* 2. 指标表 (切换 all / common / comparable) */}
      <section style={{ marginBottom: '32px' }}>
        <div
          style={{
            display: 'flex',
            alignItems: 'baseline',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '12px',
            marginBottom: '10px',
          }}
        >
          <h3 className="section-title" style={{ margin: 0, border: 'none', padding: 0 }}>
            <span className="n">贰</span> 预测精度评价指标表
          </h3>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <span style={{ fontSize: '13px', color: 'var(--ink-soft)' }}>口径切换：</span>
            <div style={{ display: 'flex', gap: '4px' }}>
              {(['all', 'common', 'comparable'] as const).map((sc) => (
                <button
                  key={sc}
                  type="button"
                  className={`btn btn-sm ${metricScope === sc ? 'btn-primary' : ''}`}
                  onClick={() => setMetricScope(sc)}
                  data-testid={`scope-tab-${sc}`}
                >
                  {sc === 'all' ? '全部点 (all)' : sc === 'common' ? '严格层 (common)' : '可比层 (comparable)'}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="table-wrap">
          <table className="academic-table" data-testid="metrics-table">
            <thead>
              <tr>
                <th>模型</th>
                <th className="text-right">评测样本数 (n_used)</th>
                <th className="text-right">平均绝对误差 (MAE)</th>
                <th className="text-right">均方根误差 (RMSE)</th>
                <th className="text-right">判定系数 (R²)</th>
                <th className="text-right">平均相对误差 (AE)<Term k="ae" /></th>
                <th className="text-right">均方百分比误差 (MSPE)<Term k="mspe" /></th>
                <th className="text-right">缺失预测数</th>
              </tr>
            </thead>
            <tbody>
              {experiment.runs?.map((run) => {
                const metricsObj = run.metrics?.[metricScope];
                const mae = metricsObj?.mae?.value;
                const rmse = metricsObj?.rmse?.value;
                const r2 = metricsObj?.r2?.value;
                const ae = metricsObj?.ae?.value;
                const mspe = metricsObj?.mspe?.value;
                const nUsed = metricsObj?.rmse?.n_used ?? metricsObj?.mae?.n_used;
                const nMissing = metricsObj?.rmse?.n_missing_pred ?? 0;

                return (
                  <tr key={run.model}>
                    <td className="font-mono" style={{ fontWeight: 700 }}>
                      {run.model.toUpperCase()}
                    </td>
                    <td className="text-right font-mono">
                      {nUsed != null ? nUsed : <span className="null-text">无</span>}
                    </td>
                    <td className="text-right font-mono">
                      {mae != null ? formatScientific(mae) : <span className="null-text">无</span>}
                    </td>
                    <td className="text-right font-mono">
                      {rmse != null ? formatScientific(rmse) : <span className="null-text">无</span>}
                    </td>
                    <td className="text-right font-mono">
                      {r2 != null ? formatScientific(r2) : <span className="null-text">无</span>}
                    </td>
                    <td className="text-right font-mono">
                      {ae != null ? formatScientific(ae) : <span className="null-text">无</span>}
                    </td>
                    <td className="text-right font-mono">
                      {mspe != null ? formatScientific(mspe) : <span className="null-text">无</span>}
                    </td>
                    <td className="text-right font-mono">{nMissing}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* 3. 拟合图与预测对比图 */}
      <section style={{ marginBottom: '36px' }}>
        <h3 className="section-title">
          <span className="n">叁</span> 可靠性拟合与预测图谱
        </h3>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(500px, 1fr))', gap: '20px' }}>
          {/* 累计失效拟合图 */}
          <div className="chart-card" data-testid="chart-fit">
            <div className="chart-header">
              <span className="chart-no">图 1</span>
              <span className="chart-title">累计失效均值函数拟合 (m(t))</span>
              <ChartAnnotations page="experiment" chart="fit" id={String(experiment.id)} />
            </div>
            <EChart options={cumulativeFitChartOption} height={340} />
            <div className="chart-note">
              {/* M3 要求：注明 curve 为 null 的模型原因 */}
              {experiment.runs?.filter((r) => !r.curve).map((r) => (
                <div key={r.model} style={{ color: 'var(--rubric)' }}>
                  ★ <b>{r.model.toUpperCase()} 未绘制均值曲线：</b>
                  {r.curve_note || '—'}
                </div>
              ))}
            </div>
          </div>

          {/* 失效间隔预测对比图 */}
          <div className="chart-card" data-testid="chart-pred">
            <div className="chart-header">
              <span className="chart-no">图 2</span>
              <span className="chart-title">{grouped ? "分组失效数预测对比" : "失效间隔点预测对比"}</span>
              <ChartAnnotations page="experiment" chart="prediction" id={String(experiment.id)} />
            </div>
            {isPredLoading ? (
              <div style={{ padding: '80px', textAlign: 'center' }}>载入逐点预测数据...</div>
            ) : (
              <EChart options={predictionComparisonChartOption} height={340} />
            )}
            <div className="chart-note">
              实线为{grouped ? '各组实际失效数' : '实际失效间隔'}，虚线为模型预测；图例 RMSE 直接来自指标，红标为没有给出预测的点。
            </div>
          </div>
        </div>
      </section>
      <AssistantPanel key={experiment.id} experimentId={experiment.id} />
    </div>
  );
};
