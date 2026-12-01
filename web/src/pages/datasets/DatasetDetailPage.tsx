/**
 * 数据集详情页面 (/datasets/:name)
 * 包含：元数据概况卡片、四类学术图表（阶梯/散点或柱状/Laplace/算术平均）与模型推荐推理链面板
 * 严格红线：空值显式显示为“无”，绝不填充为 0
 */

import { ReportButton } from '../../components/datasets/ReportButton';
import { ChartAnnotations, TalkDownload } from '../../components/common/ChartAnnotations';
import { InsightsBlock } from '../../components/common/InsightsBlock';
import { Term } from '../../components/common/Term';
import React, { useMemo } from 'react';
import { useParams, Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import { EChart } from '../../components/common/EChart';
import { formatScientific } from '../../utils/format';
import type { EChartsOption } from 'echarts';

const CONFIDENCE_BADGES: Record<string, { label: string; badgeClass: string }> = {
  high: { label: '高置信度', badgeClass: 'badge-olive' },
  medium: { label: '中置信度', badgeClass: 'badge-amber' },
  low: { label: '低置信度 (临界区)', badgeClass: 'badge-rubric' },
  none: { label: '证据不足', badgeClass: 'badge' },
};

export const DatasetDetailPage: React.FC = () => {
  const { name } = useParams<{ name: string }>();

  // 数据集详情查询
  const {
    data: detail,
    isLoading: isDetailLoading,
    error: detailError,
  } = useQuery({
    queryKey: ['dataset-detail', name],
    queryFn: () => api.getDatasetDetail(name!),
    enabled: !!name,
  });

  // 观测数据查询（用于图一、图二）
  const {
    data: observations,
    isLoading: isObsLoading,
  } = useQuery({
    queryKey: ['dataset-observations', name],
    queryFn: () => api.getDatasetObservations(name!),
    enabled: !!name,
  });

  // 推荐结果查询
  const {
    data: recommendation,
    isLoading: isRecLoading,
    error: recError,
  } = useQuery({
    queryKey: ['dataset-recommendation', name],
    queryFn: () => api.getDatasetRecommendation(name!),
    enabled: !!name,
  });

  // 1. 累计失效阶梯图配置
  const cumulativeChartOption = useMemo<EChartsOption>(() => {
    if (!observations) return {};

    const points: [number, number][] = [[0, 0]];

    if (observations.events && observations.events.length > 0) {
      observations.events.forEach((ev) => {
        points.push([ev.time, ev.index]);
      });
    } else if (observations.groups && observations.groups.length > 0) {
      let cum = 0;
      observations.groups.forEach((g) => {
        cum += g.count;
        points.push([g.t_end, cum]);
      });
    }

    return {
      tooltip: {
        trigger: 'axis',
        formatter: (params: unknown) => {
          const pList = params as Array<{ data?: [number, number] }>;
          const pt = pList[0]?.data;
          if (!pt) return '';
          return `时刻: ${pt[0]} ${observations.unit}<br/>累计失效: ${pt[1]} 次`;
        },
      },
      grid: { left: 65, right: 30, bottom: 45, top: 25 },
      xAxis: {
        type: 'value',
        name: `时间 (${observations.unit})`,
        nameLocation: 'middle',
        nameGap: 26,
      },
      yAxis: {
        type: 'value',
        name: '累计失效数',
      },
      series: [
        {
          name: '实际累计失效',
          type: 'line',
          step: 'end',
          data: points,
          lineStyle: { color: '#8C2B1D', width: 2 },
          itemStyle: { color: '#8C2B1D' },
          symbol: 'none',
        },
      ],
    };
  }, [observations]);

  // 2. 失效间隔散点图 或 分组柱状图配置
  const intervalOrGroupChartOption = useMemo<EChartsOption>(() => {
    if (!observations) return {};

    if (observations.events && observations.events.length > 0) {
      const data = observations.events.map((ev) => [ev.index, ev.interval]);
      return {
        tooltip: {
          trigger: 'item',
          formatter: (params: unknown) => {
            const p = params as { data?: [number, number] };
            const pt = p.data;
            if (!pt) return '';
            return `第 ${pt[0]} 次失效<br/>间隔时长: ${formatScientific(pt[1])} ${observations.unit}`;
          },
        },
        grid: { left: 65, right: 30, bottom: 45, top: 25 },
        xAxis: {
          type: 'value',
          name: '失效序号 i',
          nameLocation: 'middle',
          nameGap: 26,
        },
        yAxis: {
          type: 'value',
          name: `间隔时间 (${observations.unit})`,
        },
        series: [
          {
            name: '失效间隔',
            type: 'scatter',
            data,
            symbolSize: 6,
            itemStyle: { color: '#2D4A6E', opacity: 0.8 },
          },
        ],
      };
    }

    if (observations.groups && observations.groups.length > 0) {
      const xLabels = observations.groups.map(
        (g) => `${g.t_start}-${g.t_end}`
      );
      const counts = observations.groups.map((g) => g.count);
      return {
        tooltip: {
          trigger: 'axis',
          formatter: (params: unknown) => {
            const pList = params as Array<{ name?: string; value?: number }>;
            const p = pList[0];
            if (!p) return '';
            return `区间: ${p.name} ${observations.unit}<br/>失效频数: ${p.value} 次`;
          },
        },
        grid: { left: 65, right: 30, bottom: 45, top: 25 },
        xAxis: {
          type: 'category',
          data: xLabels,
          name: `区间 (${observations.unit})`,
        },
        yAxis: {
          type: 'value',
          name: '故障次数',
        },
        series: [
          {
            name: '失效计数',
            type: 'bar',
            data: counts,
            itemStyle: { color: '#5A6B28' },
          },
        ],
      };
    }

    return {};
  }, [observations]);

  // 3. Laplace 因子曲线配置
  const laplaceChartOption = useMemo<EChartsOption>(() => {
    if (!detail?.laplace || detail.laplace.length === 0) return {};

    const threshold = detail.trend.threshold || 1.96;
    const data = detail.laplace.map((p) => [p.k, p.u]);

    const markPoints = [];
    if (detail.trend.peak_k != null && detail.trend.peak_u != null) {
      markPoints.push({
        name: '峰值点',
        coord: [detail.trend.peak_k, detail.trend.peak_u] as [number, number],
        value: `峰值 u=${formatScientific(detail.trend.peak_u)}`,
        symbol: 'diamond',
        symbolSize: 10,
        itemStyle: { color: '#8C2B1D' },
        label: { show: true, position: 'top' as const, formatter: '峰值' },
      });
    }

    return {
      tooltip: {
        trigger: 'axis',
        formatter: (params: unknown) => {
          const pList = params as Array<{ data?: [number, number] }>;
          const pt = pList[0]?.data;
          if (!pt) return '';
          return `k = ${pt[0]}<br/>Laplace u(k) = ${formatScientific(pt[1])}`;
        },
      },
      grid: { left: 65, right: 30, bottom: 45, top: 25 },
      xAxis: {
        type: 'value',
        name: '历史长度 k',
        nameLocation: 'middle',
        nameGap: 26,
      },
      yAxis: {
        type: 'value',
        name: 'Laplace 统计量 u(k)',
      },
      series: [
        {
          name: 'Laplace u(k)',
          type: 'line',
          data,
          lineStyle: { color: '#2D4A6E', width: 2 },
          itemStyle: { color: '#2D4A6E' },
          markLine: {
            silent: true,
            lineStyle: { type: 'dashed', color: '#8C2B1D', width: 1.5 },
            data: [
              {
                yAxis: threshold,
                label: { formatter: `+${threshold} (退化界限)`, position: 'insideEndTop' },
              },
              {
                yAxis: -threshold,
                label: { formatter: `-${threshold} (增长界限)`, position: 'insideEndBottom' },
              },
            ],
          },
          markPoint: {
            data: markPoints,
          },
        },
      ],
    };
  }, [detail]);

  // 4. 算术平均曲线配置
  const runningMeanOption = useMemo<EChartsOption>(() => {
    if (!detail?.running_mean || detail.running_mean.length === 0) return {};

    const data = detail.running_mean.map((val, idx) => [idx + 1, val]);

    return {
      tooltip: {
        trigger: 'axis',
        formatter: (params: unknown) => {
          const pList = params as Array<{ data?: [number, number] }>;
          const pt = pList[0]?.data;
          if (!pt) return '';
          return `序号 k = ${pt[0]}<br/>平均间隔: ${formatScientific(pt[1])} ${detail.unit}`;
        },
      },
      grid: { left: 65, right: 30, bottom: 45, top: 25 },
      xAxis: {
        type: 'value',
        name: '失效序号 k',
        nameLocation: 'middle',
        nameGap: 26,
      },
      yAxis: {
        type: 'value',
        name: `平均间隔 (${detail.unit})`,
      },
      series: [
        {
          name: '算术平均',
          type: 'line',
          data,
          lineStyle: { color: '#5A6B28', width: 2 },
          itemStyle: { color: '#5A6B28' },
        },
      ],
    };
  }, [detail]);

  if (isDetailLoading) {
    return (
      <div className="parch-card" style={{ textAlign: 'center', padding: '60px' }}>
        <span>正在载入数据集详情与趋势检验结果...</span>
      </div>
    );
  }

  if (detailError || !detail) {
    return (
      <div className="pitfall" role="alert">
        <div className="pitfall-title">数据读取失败</div>
        <div>{(detailError as Error)?.message || '无法获取数据集详情'}</div>
        <div style={{ marginTop: '12px' }}>
          <Link to="/datasets" className="btn btn-sm">
            ← 返回数据集列表
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="dataset-detail-page">
      {/* 标题栏 */}
      <header className="page-header">
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <Link to="/datasets" style={{ fontSize: '13px', color: 'var(--ink-soft)' }}>
            数据集列表
          </Link>
          <span style={{ color: 'var(--rule)' }}>/</span>
          <span style={{ fontSize: '13px', color: 'var(--rubric)' }}>{detail.name}</span>
        </div>

        <div className="page-title">
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
            <span>数据集：{detail.name}</span>
            <span className={`badge ${detail.source === 'upload' ? 'badge-amber' : ''}`}>
              {detail.source === 'upload' ? '外部上传' : '内置数据集'}
            </span>
          </div>

          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
            <Link
              to={`/diagnose?dataset=${encodeURIComponent(detail.name)}&profile_model=go`}
              className="btn btn-sm"
            >
              参数剖面诊断 →
            </Link>
            <Link
              to={`/conclusion?dataset=${encodeURIComponent(detail.name)}`}
              className="btn btn-sm"
            >
              发布结论卡 →
            </Link>
            {detail.source === 'builtin' && (
            <ReportButton name={detail.name} />
          )}
          {detail.data_kind !== 'grouped_counts' && (
            <Link to={`/audit?dataset=${encodeURIComponent(detail.name)}`} className="btn btn-sm">泄漏审计 →</Link>
          )}
          <Link to={`/modeling?dataset=${encodeURIComponent(detail.name)}`} className="btn btn-primary btn-sm">
              使用此数据集建模 →
            </Link>
          </div>
        </div>
        <div className="ornament">
          <span />
        </div>
      </header>

      {/* 概况卡片 (严守红线：空值显式输出“无”) */}
      <section className="decree-card" data-testid="eda-overview-card">
        <div style={{ fontSize: '15px', fontWeight: 900, color: 'var(--rubric)', letterSpacing: '0.15em' }}>
          ◆ 数据集探索性统计概况 (EDA Summary)
        </div>

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
            gap: '14px 20px',
            fontSize: '14px',
          }}
        >
          <div>
            <span style={{ color: 'var(--ink-soft)' }}>统计口径：</span>
            <b>{detail.data_kind}</b>
          </div>
          <div>
            <span style={{ color: 'var(--ink-soft)' }}>时间单位：</span>
            <b className="font-mono">{detail.unit}</b>
          </div>
          <div>
            <span style={{ color: 'var(--ink-soft)' }}>样本总量 (n)：</span>
            <b className="font-mono">{detail.n}</b>
          </div>
          <div>
            <span style={{ color: 'var(--ink-soft)' }}>是否包含删失：</span>
            <b>{detail.censored ? '是' : '否'}</b>
          </div>
          <div>
            <span style={{ color: 'var(--ink-soft)' }}>平均间隔 (Mean)：</span>
            {detail.mean != null ? (
              <b className="font-mono">{formatScientific(detail.mean)}</b>
            ) : (
              <span className="null-text">无 (分组数据不适用)</span>
            )}
          </div>
          <div>
            <span style={{ color: 'var(--ink-soft)' }}>中位数 (Median)：</span>
            {detail.median != null ? (
              <b className="font-mono">{formatScientific(detail.median)}</b>
            ) : (
              <span className="null-text">无</span>
            )}
          </div>
          <div>
            <span style={{ color: 'var(--ink-soft)' }}>变异系数 (CV)：</span>
            {detail.cv != null ? (
              <b className="font-mono">{formatScientific(detail.cv)}</b>
            ) : (
              <span className="null-text">无</span>
            )}
          </div>
          <div>
            <span style={{ color: 'var(--ink-soft)' }}>异常值个数 (Outliers)：</span>
            {detail.outlier_count != null ? (
              <b className="font-mono">{detail.outlier_count}</b>
            ) : (
              <span className="null-text">无</span>
            )}
          </div>
          <div>
            <span style={{ color: 'var(--ink-soft)' }}>零间隔位置 (Zero Indices)：</span>
            {detail.zero_indices && detail.zero_indices.length > 0 ? (
              <b className="font-mono">[{detail.zero_indices.join(', ')}]</b>
            ) : (
              <span style={{ color: 'var(--ink-soft)' }}>无零间隔</span>
            )}
          </div>
          <div>
            <span style={{ color: 'var(--ink-soft)' }}>可被 60 整除比例：</span>
            {detail.divisible_by_60 != null ? (
              <b className="font-mono">{(detail.divisible_by_60 * 100).toFixed(1)}%</b>
            ) : (
              <span className="null-text">无</span>
            )}
          </div>
        </div>

        {detail.trend.reasons && detail.trend.reasons.length > 0 && (
          <div style={{ borderTop: '1px dotted var(--rule)', paddingTop: '10px', fontSize: '13.5px' }}>
            <span style={{ color: 'var(--rubric)', fontWeight: 600 }}>初判趋势判定理由：</span>
            {detail.trend.reasons.join('；')}
          </div>
        )}
      </section>

      {name && <TalkDownload target={{ dataset: name }} />}
      {name && <InsightsBlock kind="dataset" id={name} title="数据解读" />}
      {name && <InsightsBlock kind="health" id={name} title="数据体检（只检查，不修改数据）" />}

      {/* 四张学术图表容器 */}
      <section style={{ marginBottom: '36px' }}>
        <h3 className="section-title">
          <span className="n">壹</span> 观测曲线与趋势检验图
        </h3>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(500px, 1fr))', gap: '20px' }}>
          {/* 图一：累计失效阶梯图 */}
          <div className="chart-card" data-testid="chart-cumulative">
            <div className="chart-header">
              <span className="chart-no">图 1</span>
              <span className="chart-title">累计失效阶梯图</span>
              {name && <ChartAnnotations page="dataset" chart="cumulative" id={name} />}
            </div>
            {isObsLoading ? (
              <div style={{ padding: '60px', textAlign: 'center' }}>载入观测数据...</div>
            ) : (
              <EChart options={cumulativeChartOption} height={300} />
            )}
            <div className="chart-note">
              依课件约定以实线阶梯呈现，时刻纵坐标对应当前累计发生的失效数。
            </div>
          </div>

          {/* 图二：失效间隔散点图 或 分组柱状图 */}
          <div className="chart-card" data-testid="chart-interval">
            <div className="chart-header">
              <span className="chart-no">图 2</span>
              <span className="chart-title">
                {detail.data_kind === 'grouped_counts' ? '分组失效计数柱状图' : '失效间隔散点图'}
              </span>
              {name && <ChartAnnotations page="dataset" chart="observations" id={name} />}
            </div>
            {isObsLoading ? (
              <div style={{ padding: '60px', textAlign: 'center' }}>载入观测数据...</div>
            ) : (
              <EChart options={intervalOrGroupChartOption} height={300} />
            )}
            <div className="chart-note">
              {detail.data_kind === 'grouped_counts'
                ? '分组数据按每组时间区间统计故障频数。'
                : '每个点是一次失效间隔，横轴为失效序号。'}
            </div>
          </div>

          {/* 图三：Laplace 因子曲线 */}
          <div className="chart-card" data-testid="chart-laplace">
            <div className="chart-header">
              <span className="chart-no">图 3</span>
              <span className="chart-title">滚动 Laplace 因子检验曲线<Term k="laplace" /></span>
              {name && <ChartAnnotations page="dataset" chart="laplace" id={name} />}
            </div>
            <EChart options={laplaceChartOption} height={300} />
            <div className="chart-note">
              水平虚线为 ±{formatScientific(detail.trend.threshold)}。末值低于下线判为增长，高于上线判为退化；峰值显著且峰后单独检验也显著时判为 S 型。
            </div>
          </div>

          {/* 图四：算术平均曲线 */}
          <div className="chart-card" data-testid="chart-running-mean">
            <div className="chart-header">
              <span className="chart-no">图 4</span>
              <span className="chart-title">算术平均失效间隔曲线</span>
              {name && <ChartAnnotations page="dataset" chart="mean_interval" id={name} />}
            </div>
            {detail.running_mean && detail.running_mean.length > 0 ? (
              <EChart options={runningMeanOption} height={300} />
            ) : (
              <div style={{ padding: '80px 20px', textAlign: 'center', color: 'var(--ink-soft)' }}>
                <span className="null-text">无算术平均序列</span>（分组计数数据不适用单间隔均值序列计算）
              </div>
            )}
            <div className="chart-note">
              τ(k) 是前 k 个间隔的平均值，用于印证 Laplace 判定（描述性判断，不是检验）。
            </div>
          </div>
        </div>
      </section>

      {/* 模型推荐面板 (H2 推理链) */}
      <section className="parch-card" data-testid="recommendation-panel" style={{ marginTop: '24px' }}>
        <div
          style={{
            display: 'flex',
            alignItems: 'baseline',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '12px',
            borderBottom: '3px double var(--rule)',
            paddingBottom: '8px',
            marginBottom: '16px',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'baseline', gap: '10px' }}>
            <h3 style={{ margin: 0, fontSize: '20px', fontWeight: 900 }}>
              <span style={{ color: 'var(--rubric)', fontStyle: 'italic' }}>贰</span> 模型推荐与证据链 (H2)
            </h3>
            {recommendation && (
              <span className={`badge ${CONFIDENCE_BADGES[recommendation.confidence]?.badgeClass || 'badge'}`}>
                {CONFIDENCE_BADGES[recommendation.confidence]?.label || recommendation.confidence}
              </span>
            )}
          </div>

          {recommendation?.scope === 'full_data' && (
            <div style={{ fontSize: '12.5px', color: 'var(--rubric)', fontStyle: 'italic' }}>
              【提示】基于全部数据的探索性推荐；评测流程中的推荐只使用训练段。
            </div>
          )}
        </div>

        {isRecLoading && <div>正在计算模型推荐与推理链...</div>}
        {recError && (
          <div className="pitfall">
            <div className="pitfall-title">推荐服务暂不可用</div>
            <div>{(recError as Error).message}</div>
          </div>
        )}

        {recommendation && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
            {/* 补充说明 notes */}
            {recommendation.notes && recommendation.notes.length > 0 && (
              <div
                style={{
                  background: 'var(--wash)',
                  border: '1px solid var(--rule)',
                  padding: '10px 14px',
                  borderRadius: '2px',
                }}
              >
                <div style={{ fontSize: '13.5px', fontWeight: 700, color: 'var(--ink)', marginBottom: '4px' }}>
                  ◆ 补充说明与提示：
                </div>
                <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '13px', color: 'var(--ink-soft)' }}>
                  {recommendation.notes.map((note, idx) => (
                    <li key={idx}>{note}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* 推理链步骤 */}
            <div>
              <div style={{ fontSize: '14.5px', fontWeight: 700, color: 'var(--ink)', marginBottom: '8px' }}>
                推理链条记录 (按推演步骤展现)：
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                {recommendation.evidence?.map((ev) => (
                  <div
                    key={ev.step}
                    style={{
                      background: 'var(--canvas-bg)',
                      border: '1px solid var(--rule)',
                      padding: '10px 14px',
                      borderRadius: '2px',
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '4px' }}>
                      <span className="badge badge-rubric">
                        {ev.step.startsWith('step_') ? `第 ${ev.step.replace('step_', '')} 步` : `第 ${ev.step} 步`}
                      </span>
                      <b style={{ fontSize: '14px', color: 'var(--ink)' }}>{ev.title}</b>
                    </div>
                    <div style={{ fontSize: '13.5px', color: 'var(--ink-soft)' }}>
                      <b>发现：</b>{ev.finding}
                    </div>
                    <div style={{ fontSize: '13.5px', color: 'var(--rubric)' }}>
                      <b>结论：</b>{ev.conclusion}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* 首选 / 备选 / 不推荐 三栏展示 */}
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))',
                gap: '16px',
              }}
            >
              {/* 首选栏 */}
              <div
                style={{
                  background: 'var(--wash-olive)',
                  border: '1.5px solid var(--olive)',
                  padding: '14px 16px',
                  borderRadius: '2px',
                }}
              >
                <div style={{ fontWeight: 900, color: 'var(--olive)', fontSize: '15px', marginBottom: '8px' }}>
                  ★ 首选推荐模型 (Primary)
                </div>
                {recommendation.recommended?.filter((r) => r.role === 'primary').length === 0 ? (
                  <span style={{ fontSize: '13px', color: 'var(--ink-soft)' }}>无首选模型</span>
                ) : (
                  <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '13.5px' }}>
                    {recommendation.recommended
                      ?.filter((r) => r.role === 'primary')
                      .map((item) => (
                        <li key={item.model} style={{ marginBottom: '6px' }}>
                          <b className="font-mono" style={{ textTransform: 'uppercase' }}>
                            {item.model}
                          </b>
                          <div style={{ fontSize: '12px', color: 'var(--ink-soft)' }}>
                            {item.reasons.join('；')}
                          </div>
                        </li>
                      ))}
                  </ul>
                )}
              </div>

              {/* 备选栏 */}
              <div
                style={{
                  background: 'var(--wash-indigo)',
                  border: '1.5px solid var(--indigo)',
                  padding: '14px 16px',
                  borderRadius: '2px',
                }}
              >
                <div style={{ fontWeight: 900, color: 'var(--indigo)', fontSize: '15px', marginBottom: '8px' }}>
                  ☆ 备选对照模型 (Secondary)
                </div>
                {recommendation.recommended?.filter((r) => r.role === 'secondary').length === 0 ? (
                  <span style={{ fontSize: '13px', color: 'var(--ink-soft)' }}>无备选模型</span>
                ) : (
                  <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '13.5px' }}>
                    {recommendation.recommended
                      ?.filter((r) => r.role === 'secondary')
                      .map((item) => (
                        <li key={item.model} style={{ marginBottom: '6px' }}>
                          <b className="font-mono" style={{ textTransform: 'uppercase' }}>
                            {item.model}
                          </b>
                          <div style={{ fontSize: '12px', color: 'var(--ink-soft)' }}>
                            {item.reasons.join('；')}
                          </div>
                        </li>
                      ))}
                  </ul>
                )}
              </div>

              {/* 不推荐栏 */}
              <div
                style={{
                  background: 'var(--wash)',
                  border: '1.5px solid var(--rubric)',
                  padding: '14px 16px',
                  borderRadius: '2px',
                }}
              >
                <div style={{ fontWeight: 900, color: 'var(--rubric)', fontSize: '15px', marginBottom: '8px' }}>
                  ✕ 不推荐采用模型 (Not Recommended)
                </div>
                {(!recommendation.not_recommended || recommendation.not_recommended.length === 0) ? (
                  <span style={{ fontSize: '13px', color: 'var(--ink-soft)' }}>暂无明确排除的模型</span>
                ) : (
                  <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '13.5px' }}>
                    {recommendation.not_recommended.map((item) => (
                      <li key={item.model} style={{ marginBottom: '6px' }}>
                        <b className="font-mono" style={{ textTransform: 'uppercase' }}>
                          {item.model}
                        </b>
                        <div style={{ fontSize: '12px', color: 'var(--ink-soft)' }}>
                          {item.reasons.join('；')}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>

            {/* AIC 辅助表 */}
            {recommendation.aic && recommendation.aic.length > 0 && (
              <div style={{ marginTop: '12px' }}>
                <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between' }}>
                  <div style={{ fontSize: '14px', fontWeight: 700, color: 'var(--ink)' }}>
                    经典似然模型拟合辅助表 (AIC)<Term k="aic" />
                  </div>
                  <div style={{ fontSize: '12px', color: 'var(--ink-soft)', fontStyle: 'italic' }}>
                    注：AIC 衡量拟合，不衡量预测
                  </div>
                </div>

                <div className="table-wrap" style={{ margin: '8px 0 0' }}>
                  <table className="academic-table" data-testid="aic-table">
                    <thead>
                      <tr>
                        <th>模型 (Model)</th>
                        <th>收敛状态 (Status)</th>
                        <th className="text-right">赤池信息量 (AIC)</th>
                        <th className="text-right">最大对数似然 (Log-Likelihood)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {recommendation.aic.map((row) => (
                        <tr key={row.model}>
                          <td className="font-mono" style={{ fontWeight: 600 }}>
                            {row.model.toUpperCase()}
                          </td>
                          <td>
                            <span className={`badge ${row.status === 'OK' ? 'badge-olive' : 'badge-rubric'}`}>
                              {row.status}
                            </span>
                          </td>
                          <td className="text-right font-mono">
                            {row.aic != null ? formatScientific(row.aic) : <span className="null-text">无</span>}
                          </td>
                          <td className="text-right font-mono">
                            {row.log_lik != null ? formatScientific(row.log_lik) : <span className="null-text">无</span>}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
};
