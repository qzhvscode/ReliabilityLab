/**
 * 模型评测综合对比页面 (ComparePage)
 * 路径：/experiments/:id/compare 或 /compare
 *
 * 科学原则：
 * 1. 严格只展示后端计算给出的指标、排名与累计误差，前端不重排、不平滑、不补全；
 * 2. rank 为 null 的模型放在表尾并明确标示原因；
 * 3. 柱状图不截断坐标轴，R² 为负时向下绘制；
 * 4. 累计绝对误差曲线横轴为 indices，null 值断开连线；
 * 5. 残差检验表结果为 null 时原样展示 note 说明。
 */

import { InsightsBlock } from '../../components/common/InsightsBlock';
import { Term } from '../../components/common/Term';
import React, { useState, useMemo, useCallback } from 'react';
import { useParams, useSearchParams, Link, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import type { EChartsOption } from 'echarts';
import { api } from '../../api/client';
import type { Comparison, ComparisonScopeModel } from '../../types/api';
import { EChart } from '../../components/common/EChart';
import { formatScientific } from '../../utils/format';

export const ComparePage: React.FC = () => {
  const { id: paramId } = useParams<{ id: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const [ensembles, setEnsembles] = useState(false);
  const expId = paramId || searchParams.get('experiment_id') || '1';

  // 口径切换：all / common / comparable
  const [metricScope, setMetricScope] = useState<'all' | 'common' | 'comparable'>('all');

  // 读取所有实验列表，便于下拉切换
  const { data: experiments } = useQuery({
    queryKey: ['experiments-list-compact'],
    queryFn: () => api.getExperiments(30),
  });

  // 读取对比数据
  const {
    data: comparison,
    isLoading,
    error,
  } = useQuery<Comparison>({
    queryKey: ['experiment-comparison', expId, ensembles],
    queryFn: () => api.getExperimentComparison(expId, ensembles),
  });

  // 当前选中口径的数据
  const currentScope = comparison?.scopes?.[metricScope];

  // 1. 名次表排序：严格按 rank 升序，rank 为 null 的模型置于表尾
  const sortedModels = useMemo<ComparisonScopeModel[]>(() => {
    if (!currentScope?.models) return [];
    return [...currentScope.models].sort((a, b) => {
      if (a.rank == null && b.rank == null) return 0;
      if (a.rank == null) return 1;
      if (b.rank == null) return -1;
      return a.rank - b.rank;
    });
  }, [currentScope]);

  // 2. 五项指标柱状图 options
  const createMetricBarOption = useCallback(
    (
      metricKey: 'mae' | 'rmse' | 'r2' | 'ae' | 'mspe',
      title: string,
      color: string
    ): EChartsOption => {
      if (!sortedModels || sortedModels.length === 0) return {};
      const categories = sortedModels.map((m) => m.model.toUpperCase());
      const dataValues = sortedModels.map((m) => m.metrics?.[metricKey] ?? null);

      return {
        tooltip: {
          trigger: 'axis',
          axisPointer: { type: 'shadow' },
          formatter: (params: unknown) => {
            const arr = params as Array<{ name: string; value: number | null }>;
            if (!arr || arr.length === 0) return '';
            const p = arr[0];
            return `<b>${p.name}</b><br/>${title}: ${
              p.value != null ? formatScientific(p.value) : '无'
            }`;
          },
        },
        grid: { left: 55, right: 20, top: 25, bottom: 35 },
        xAxis: {
          type: 'category',
          data: categories,
          axisLabel: { fontSize: 11 },
        },
        yAxis: {
          type: 'value',
          scale: true,
          // R² 为负时自动向下画，不截断坐标轴
          splitLine: { lineStyle: { type: 'dashed', color: '#D4C4A8' } },
        },
        series: [
          {
            name: title,
            type: 'bar',
            data: dataValues,
            itemStyle: {
              color: (params) => {
                const val = typeof params.value === 'number' ? params.value : null;
                if (val != null && val < 0) {
                  return '#8C2B1D'; // 负值用朱砂色向下绘制
                }
                return color;
              },
            },
            barMaxWidth: 32,
          },
        ],
      };
    },
    [sortedModels]
  );

  const maeBarOption = useMemo(() => createMetricBarOption('mae', 'MAE', '#2D4A6E'), [createMetricBarOption]);
  const rmseBarOption = useMemo(() => createMetricBarOption('rmse', 'RMSE', '#8C2B1D'), [createMetricBarOption]);
  const r2BarOption = useMemo(() => createMetricBarOption('r2', 'R²', '#5A6B28'), [createMetricBarOption]);
  const aeBarOption = useMemo(() => createMetricBarOption('ae', 'AE', '#9A5816'), [createMetricBarOption]);
  const mspeBarOption = useMemo(() => createMetricBarOption('mspe', 'MSPE', '#6B2D5C'), [createMetricBarOption]);

  // 3. 累计绝对误差曲线 (Cumulative Absolute Error)
  const cumulativeErrorOption = useMemo<EChartsOption>(() => {
    if (!currentScope || !currentScope.cumulative_abs_error || currentScope.cumulative_abs_error.length === 0) {
      return {};
    }
    const indices = currentScope.indices || [];
    const colors = ['#8C2B1D', '#2D4A6E', '#5A6B28', '#9A5816', '#6B2D5C', '#3A506B'];

    const series = currentScope.cumulative_abs_error.map((cae, idx) => ({
      name: cae.model.toUpperCase(),
      type: 'line' as const,
      // values 中的 null 断开连线，不连过去
      data: indices.map((x, i) => [x, cae.values[i] ?? null]),
      connectNulls: false,
      lineStyle: { width: 2, color: colors[idx % colors.length] },
      itemStyle: { color: colors[idx % colors.length] },
      symbolSize: 3,
    }));

    return {
      tooltip: {
        trigger: 'axis',
        formatter: (params: unknown) => {
          const arr = params as Array<{ seriesName: string; data: [number, number | null] }>;
          if (!arr || arr.length === 0) return '';
          const xVal = arr[0].data[0];
          let out = `<b>失效序号: ${xVal}</b><br/>`;
          arr.forEach((item) => {
            const val = item.data[1];
            out += `${item.seriesName}: ${val != null ? formatScientific(val) : '无（中断）'}<br/>`;
          });
          return out;
        },
      },
      legend: {
        data: currentScope.cumulative_abs_error.map((c) => c.model.toUpperCase()),
        top: 6,
        right: 15,
        type: 'scroll' as const,
      },
      grid: { left: 65, right: 30, top: 45, bottom: 45 },
      xAxis: {
        type: 'value',
        name: '失效序号',
        nameLocation: 'middle',
        nameGap: 26,
        scale: true,
      },
      yAxis: {
        type: 'value',
        name: '累计绝对误差',
      },
      series,
    };
  }, [currentScope]);

  return (
    <div className="compare-page">
      {/* 头部与实验切换导航 */}
      <header className="page-header">
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <Link to="/experiments" style={{ fontSize: '13px', color: 'var(--ink-soft)' }}>
            实验列表
          </Link>
          <span style={{ color: 'var(--rule)' }}>/</span>
          <span style={{ fontSize: '13px', color: 'var(--rubric)' }}>模型综合对比</span>
        </div>

        <div className="page-title">
          <div style={{ display: 'flex', alignItems: 'center', gap: '14px', flexWrap: 'wrap' }}>
            <span>实验 #{expId} 模型综合评测对比</span>
            {comparison && (
              <span className="badge badge-olive" data-testid="compare-mode-badge">
                {comparison.mode === 'rolling' ? '滚动一步评测 (Rolling)' : '时间留出 (Holdout)'}
              </span>
            )}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            {experiments && experiments.length > 0 && (
              <select
                aria-label="选择切换对比实验"
                value={expId}
                onChange={(e) => {
                  navigate(`/experiments/${e.target.value}/compare`);
                }}
                className="font-mono"
                style={{
                  background: 'var(--canvas-bg)',
                  border: '1px solid var(--rule)',
                  padding: '5px 8px',
                  fontSize: '13px',
                }}
              >
                {experiments.map((exp) => (
                  <option key={exp.id} value={exp.id}>
                    实验 #{exp.id} · {exp.dataset} ({exp.mode})
                  </option>
                ))}
              </select>
            )}

            <Link to={`/diagnose?experiment_id=${expId}`} className="btn btn-sm">
              序贯诊断 →
            </Link>
            <Link to={`/experiments/${expId}`} className="btn btn-sm">
              查看实验详情 →
            </Link>
          </div>
        </div>

        <div className="ornament">
          <span />
        </div>
      </header>

      {/* 载入与错误状态 */}
      {isLoading && (
        <div className="parch-card" style={{ padding: '60px', textAlign: 'center' }}>
          正在载入模型多口径对比数据与残差检验记录...
        </div>
      )}

      {error && (
        <div className="pitfall" role="alert">
          <div className="pitfall-title">对比数据读取失败</div>
          <div>{(error as Error)?.message || '无法获取该实验的模型对比数据'}</div>
          <div style={{ marginTop: '12px' }}>
            <Link to="/experiments" className="btn btn-sm">
              ← 返回实验列表
            </Link>
          </div>
        </div>
      )}

      {comparison && (
        <>
          {comparison.selected_evaluation && <p className="info-callout">选定之后的评估</p>}
          {comparison.evaluation_target === 'interval_failure_count' && <p>评分对象为各组的失效数，MAE 的单位为失效数。</p>}
          <InsightsBlock kind="experiment" id={String(expId)} title="实验解读" />

          {comparison.mode === 'rolling' && comparison.evaluation_target !== 'interval_failure_count' && (
            <label style={{ display: 'block', marginBottom: 12 }}>
              <input type="checkbox" checked={ensembles} onChange={(e) => setEnsembles(e.target.checked)} /> 加入四种组合模型（权重只用之前的误差；加入后共同点与名次重新计算，解读面板仍只针对单模型）
            </label>
          )}

          {/* 口径切换面板 */}
          <section className="parch-card" style={{ marginBottom: '24px' }}>
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                flexWrap: 'wrap',
                gap: '12px',
              }}
            >
              <div>
                <b style={{ fontSize: '15px', color: 'var(--ink)' }}>对比评测口径选择：</b>
                <span style={{ fontSize: '13px', color: 'var(--ink-soft)', marginLeft: '6px' }}>
                  （各口径对应不同样本包容度，切换后全页面同步刷新）
                </span>
              </div>

              <div style={{ display: 'flex', gap: '6px' }}>
                {(['all', 'common', 'comparable'] as const).map((sc) => (
                  <button
                    key={sc}
                    type="button"
                    className={`btn btn-sm ${metricScope === sc ? 'btn-primary' : ''}`}
                    onClick={() => setMetricScope(sc)}
                    data-testid={`scope-btn-${sc}`}
                  >
                    {sc === 'all'
                      ? '全部点 (all)'
                      : sc === 'common'
                      ? '严格层 (common)'
                      : '可比层 (comparable)'}
                  </button>
                ))}
              </div>
            </div>
          </section>

          {/* 1. 名次表 */}
          <section style={{ marginBottom: '36px' }}>
            <h3 className="section-title">
              <span className="n">壹</span> 模型综合性能排名榜 (Ranking Table)
            </h3>

            <div className="table-wrap">
              <table className="academic-table" data-testid="comparison-rank-table">
                <thead>
                  <tr>
                    <th style={{ width: '90px' }}>名次</th>
                    <th>模型</th>
                    <th className="text-right">评测样本数 (n_used)</th>
                    <th className="text-right">平均绝对误差 (MAE)</th>
                    <th className="text-right">均方根误差 (RMSE)</th>
                    <th className="text-right">判定系数 (R²)</th>
                    <th className="text-right">平均相对误差 (AE)<Term k="ae" /></th>
                    <th className="text-right">均方百分比误差 (MSPE)<Term k="mspe" /></th>
                    <th>评测状态与未入榜原因</th>
                  </tr>
                </thead>
                <tbody>
                  {sortedModels.map((row) => {
                    const isUnranked = row.rank == null;
                    const excludedEntry = comparison.excluded?.find(
                      (ex) => ex.model === row.model
                    );
                    return (
                      <tr
                        key={row.model}
                        data-testid={`compare-row-${row.model}`}
                        style={{
                          background: isUnranked ? 'var(--wash)' : undefined,
                          borderLeft: isUnranked ? '4px solid var(--rubric)' : undefined,
                        }}
                      >
                        <td>
                          {row.rank != null ? (
                            <span
                              className={`badge ${
                                row.rank === 1 ? 'badge-rubric' : 'badge-olive'
                              }`}
                              style={{ fontWeight: 700 }}
                            >
                              第 {row.rank} 名
                            </span>
                          ) : (
                            <span className="badge badge-rubric">未入榜</span>
                          )}
                        </td>
                        <td className="font-mono" style={{ fontWeight: 700 }}>
                          {row.model.toUpperCase()}
                        </td>
                        <td className="text-right font-mono">{row.n_used}</td>
                        <td className="text-right font-mono">
                          {row.metrics?.mae != null ? (
                            formatScientific(row.metrics.mae)
                          ) : (
                            <span className="null-text">无</span>
                          )}
                        </td>
                        <td className="text-right font-mono">
                          {row.metrics?.rmse != null ? (
                            formatScientific(row.metrics.rmse)
                          ) : (
                            <span className="null-text">无</span>
                          )}
                        </td>
                        <td className="text-right font-mono">
                          {row.metrics?.r2 != null ? (
                            formatScientific(row.metrics.r2)
                          ) : (
                            <span className="null-text">无</span>
                          )}
                        </td>
                        <td className="text-right font-mono">
                          {row.metrics?.ae != null ? (
                            formatScientific(row.metrics.ae)
                          ) : (
                            <span className="null-text">无</span>
                          )}
                        </td>
                        <td className="text-right font-mono">
                          {row.metrics?.mspe != null ? (
                            formatScientific(row.metrics.mspe)
                          ) : (
                            <span className="null-text">无</span>
                          )}
                        </td>
                        <td
                          style={{
                            fontSize: '12.5px',
                            color: isUnranked ? 'var(--rubric)' : 'var(--ink-soft)',
                          }}
                        >
                          {excludedEntry?.reason ||
                            (isUnranked ? '未排名（接口未给出原因）' : '已排名')}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          {/* 2. 五项指标柱状图 */}
          <section style={{ marginBottom: '36px' }}>
            <h3 className="section-title">
              <span className="n">贰</span> 五项精度指标多维对比柱状图
            </h3>

            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))',
                gap: '16px',
              }}
            >
              {/* MAE */}
              <div className="chart-card">
                <div className="chart-header">
                  <span className="chart-no">图 1</span>
                  <span className="chart-title">平均绝对误差 (MAE) · 越小越优</span>
                </div>
                <EChart options={maeBarOption} height={220} />
              </div>

              {/* RMSE */}
              <div className="chart-card">
                <div className="chart-header">
                  <span className="chart-no">图 2</span>
                  <span className="chart-title">均方根误差 (RMSE) · 越小越优</span>
                </div>
                <EChart options={rmseBarOption} height={220} />
              </div>

              {/* R² (负数向下绘制，不截断坐标轴) */}
              <div className="chart-card" data-testid="chart-card-r2">
                <div className="chart-header">
                  <span className="chart-no">图 3</span>
                  <span className="chart-title">判定系数 (R²) · 负值向下标示</span>
                </div>
                <EChart options={r2BarOption} height={220} />
              </div>

              {/* AE */}
              <div className="chart-card">
                <div className="chart-header">
                  <span className="chart-no">图 4</span>
                  <span className="chart-title">平均相对误差 (AE) · 越小越优</span>
                </div>
                <EChart options={aeBarOption} height={220} />
              </div>

              {/* MSPE */}
              <div className="chart-card">
                <div className="chart-header">
                  <span className="chart-no">图 5</span>
                  <span className="chart-title">均方百分比误差 (MSPE) · 越小越优</span>
                </div>
                <EChart options={mspeBarOption} height={220} />
              </div>
            </div>
          </section>

          {/* 3. 累计绝对误差曲线 (仅滚动实验展示) */}
          <section style={{ marginBottom: '36px' }}>
            <h3 className="section-title">
              <span className="n">叁</span> 逐点累计绝对误差演进曲线 (Cumulative Absolute Error)
            </h3>

            {comparison.mode === 'rolling' && currentScope?.cumulative_abs_error?.length ? (
              <div className="chart-card" data-testid="chart-card-cumulative-error">
                <div className="chart-header">
                  <span className="chart-no">图 6</span>
                  <span className="chart-title">逐点绝对误差累计曲线 (各模型演进对比)</span>
                </div>
                <EChart options={cumulativeErrorOption} height={320} />
                <div className="chart-note">
                  横轴为测试失效序号；每一步的增量等于该步的绝对误差。没有预测的点断开，不连线。
                </div>
              </div>
            ) : (
              <div className="parch-card" style={{ padding: '24px', color: 'var(--ink-soft)' }}>
                {comparison.mode === 'rolling'
                  ? `◆ 当前口径（${metricScope}）未包含逐点累计绝对误差曲线，请切换至「共同点 (common)」或「可比层 (comparable)」查看。`
                  : '◆ 当前实验为时间顺序留出评测 (Holdout)，逐点累计绝对误差曲线仅在滚动一步评测 (Rolling Step) 下生成。'}
              </div>
            )}
          </section>

          {/* 4. 覆盖不足排除模型与残差检验 */}
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(420px, 1fr))',
              gap: '20px',
              marginBottom: '36px',
            }}
          >
            {/* 覆盖不足排除模型 */}
            <section>
              <h3 className="section-title">
                <span className="n">肆</span> 覆盖不足排除模型审查
              </h3>

              <div className="table-wrap">
                <table className="academic-table" data-testid="excluded-models-table">
                  <thead>
                    <tr>
                      <th>排除模型</th>
                      <th className="text-right">评测覆盖率</th>
                      <th>排除判定依据</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparison.excluded && comparison.excluded.length > 0 ? (
                      comparison.excluded.map((item) => (
                        <tr key={item.model}>
                          <td className="font-mono" style={{ fontWeight: 700, color: 'var(--rubric)' }}>
                            {item.model.toUpperCase()}
                          </td>
                          <td className="text-right font-mono" style={{ color: 'var(--rubric)' }}>
                            {item.coverage != null ? (
                              `${(item.coverage * 100).toFixed(1)}%`
                            ) : (
                              <span className="null-text">无</span>
                            )}
                          </td>
                          <td style={{ fontSize: '13px', color: 'var(--ink-soft)' }}>
                            {item.reason}
                          </td>
                        </tr>
                      ))
                    ) : (
                      <tr>
                        <td colSpan={3} style={{ textAlign: 'center', color: 'var(--olive)' }}>
                          ★ 参评模型均满足评测覆盖门槛 (≥50%)，无被排除模型
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>

            {/* 残差白噪声与自相关检验 */}
            <section>
              <h3 className="section-title">
                <span className="n">伍</span> 残差自相关与游程检验表
              </h3>

              <div className="table-wrap">
                <table className="academic-table" data-testid="residual-tests-table">
                  <thead>
                    <tr>
                      <th>模型</th>
                      <th className="text-right">样本数</th>
                      <th className="text-right">残差均值</th>
                      <th className="text-right">标准差</th>
                      <th className="text-right">Ljung-Box (p)</th>
                      <th className="text-right">Runs (z)</th>
                      <th>说明</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparison.residual_tests?.map((r) => (
                      <tr key={r.model}>
                        <td className="font-mono" style={{ fontWeight: 700 }}>
                          {r.model.toUpperCase()}
                        </td>
                        <td className="text-right font-mono">{r.n}</td>
                        <td className="text-right font-mono">
                          {r.mean != null ? formatScientific(r.mean) : <span className="null-text">无</span>}
                        </td>
                        <td className="text-right font-mono">
                          {r.std != null ? formatScientific(r.std) : <span className="null-text">无</span>}
                        </td>
                        <td className="text-right font-mono">
                          {r.ljung_box_p != null ? (
                            formatScientific(r.ljung_box_p)
                          ) : (
                            <span className="null-text">无</span>
                          )}
                        </td>
                        <td className="text-right font-mono">
                          {r.runs_z != null ? formatScientific(r.runs_z) : <span className="null-text">无</span>}
                        </td>
                        <td style={{ fontSize: '12.5px', color: r.note ? 'var(--rubric)' : 'var(--ink-soft)' }}>
                          {r.note ? r.note : <span className="null-text">—</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  );
};
