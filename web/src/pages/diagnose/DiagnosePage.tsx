/**
 * 模型预测质量诊断与剖面似然分析页面 (DiagnosePage)
 * 路径：/diagnose
 *
 * 科学原则与硬性要求：
 * 1. 严格展示后端计算出的 u-plot、y-plot、PLR 优势曲线与剖面似然点，前端不插值或平滑；
 * 2. u-plot / y-plot 必须包含对角参考线，标题呈现 D、p 值与偏差方向（偏乐观/偏悲观）；
 * 3. PLR 终值矩阵正负值区分标色；
 * 4. 剖面似然端点为 null 时在对应侧显式提示（如“上限不存在：似然山脊”），严禁将末点当作端点；
 * 5. surface 为 null 时显示 surface_note 说明；
 * 6. 422 not_rolling 与 409 prequential_unavailable 给出明确针对性引导。
 */

import React, { useState, useMemo } from 'react';
import { useSearchParams, Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import type { EChartsOption } from 'echarts';
import { api, type ApiError } from '../../api/client';
import type {
  Prequential,
  PrequentialModel,
  Profile,
} from '../../types/api';
import { EChart } from '../../components/common/EChart';
import { formatScientific } from '../../utils/format';

export const DiagnosePage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();

  // (1) 序贯诊断状态
  const expId = searchParams.get('experiment_id') || '1';
  const [referenceModel, setReferenceModel] = useState<string>('go');

  // (2) 剖面似然状态
  const datasetName = searchParams.get('dataset') || 'sys1';
  const profileModel = searchParams.get('profile_model') || 'go';

  // 读取实验列表与数据集列表供下拉切换
  const { data: experiments } = useQuery({
    queryKey: ['experiments-list-diagnose'],
    queryFn: () => api.getExperiments(30),
  });

  const { data: datasets } = useQuery({
    queryKey: ['datasets-list-diagnose'],
    queryFn: () => api.getDatasets(),
  });

  // 读取序贯预测质量诊断数据 (Prequential)
  const {
    data: prequential,
    isLoading: isPreLoading,
    error: preError,
  } = useQuery<Prequential>({
    queryKey: ['experiment-prequential', expId, referenceModel],
    queryFn: () => api.getExperimentPrequential(expId, referenceModel),
    retry: false,
  });

  // 读取剖面似然与曲面数据 (Profile)
  const {
    data: profile,
    isLoading: isProfileLoading,
    error: profileError,
  } = useQuery<Profile>({
    queryKey: ['dataset-profile', datasetName, profileModel],
    queryFn: () => api.getDatasetProfile(datasetName, profileModel),
    retry: false,
  });

  // 1. 生成 u-plot / y-plot 的配置项
  const createCalibrationPlotOption = (
    modelItem: PrequentialModel,
    type: 'u' | 'y'
  ): EChartsOption => {
    const plotData = type === 'u' ? modelItem.u_plot : modelItem.y_plot;
    if (!plotData || !plotData.points) return {};

    // 实际阶梯线点集 (确保起始点包含 [0, 0])
    const rawPoints = plotData.points;
    const stepData = rawPoints[0]?.[0] !== 0 ? [[0, 0], ...rawPoints] : rawPoints;

    return {
      tooltip: {
        trigger: 'item',
        formatter: (params: unknown) => {
          const p = params as { data: [number, number]; seriesName: string };
          if (!p.data) return '';
          return `${p.seriesName}<br/>理论分位: ${formatScientific(p.data[0])}<br/>实测累积: ${formatScientific(
            p.data[1]
          )}`;
        },
      },
      grid: { left: 45, right: 20, top: 25, bottom: 35 },
      xAxis: {
        type: 'value',
        min: 0,
        max: 1,
        splitNumber: 5,
        axisLabel: { fontSize: 10 },
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: 1,
        splitNumber: 5,
        axisLabel: { fontSize: 10 },
      },
      series: [
        // 对角理论参考线 (Uniform(0, 1))
        {
          name: '理论对角线',
          type: 'line',
          data: [
            [0, 0],
            [1, 1],
          ],
          lineStyle: { type: 'dashed', color: '#B5A07A', width: 1.5 },
          symbol: 'none',
          z: 1,
        },
        // 实测阶梯线
        {
          name: `${modelItem.model.toUpperCase()} ${type.toUpperCase()}-Plot`,
          type: 'line',
          step: 'start',
          data: stepData,
          lineStyle: { color: '#8C2B1D', width: 2 },
          itemStyle: { color: '#8C2B1D' },
          symbol: 'circle',
          symbolSize: 3,
          z: 2,
        },
      ],
    };
  };

  // 2. PLR 优势演进曲线 (ln PLR Curves)
  const plrChartOption = useMemo<EChartsOption>(() => {
    if (!prequential || !prequential.plr?.curves) return {};
    const curves = prequential.plr.curves;
    const colors = ['#2D4A6E', '#5A6B28', '#9A5816', '#6B2D5C', '#3A506B'];

    const series = curves.map((c, idx) => ({
      name: `${c.model.toUpperCase()} vs ${prequential.plr.reference.toUpperCase()}`,
      type: 'line' as const,
      data: c.steps.map((step, i) => [step, c.values[i]]),
      lineStyle: { width: 2, color: colors[idx % colors.length] },
      itemStyle: { color: colors[idx % colors.length] },
      symbolSize: 3,
    }));

    return {
      tooltip: {
        trigger: 'axis',
        formatter: (params: unknown) => {
          const arr = params as Array<{ seriesName: string; data: [number, number] }>;
          if (!arr || arr.length === 0) return '';
          let out = `<b>评测步长: ${arr[0].data[0]}</b><br/>`;
          arr.forEach((item) => {
            out += `${item.seriesName}: ln PLR = ${formatScientific(item.data[1])}<br/>`;
          });
          return out;
        },
      },
      legend: {
        data: curves.map((c) => `${c.model.toUpperCase()} vs ${prequential.plr.reference.toUpperCase()}`),
        top: 6,
        right: 15,
        type: 'scroll' as const,
      },
      grid: { left: 55, right: 25, top: 52, bottom: 40 },
      xAxis: {
        type: 'value',
        name: '步长',
        nameLocation: 'middle',
        nameGap: 24,
        scale: true,
      },
      yAxis: {
        type: 'value',
        name: '累计 ln PLR',
        splitLine: { lineStyle: { type: 'dashed', color: '#D4C4A8' } },
      },
      series: [
        // y = 0 基准虚线
        {
          name: '等价基准 (0)',
          type: 'line',
          markLine: {
            silent: true,
            symbol: 'none',
            data: [{ yAxis: 0 }],
            lineStyle: { color: '#B5A07A', width: 1.5, type: 'dashed' },
            label: { formatter: '0 基准', position: 'insideEndBottom' },
          },
        },
        ...series,
      ],
    };
  }, [prequential]);

  // 3. GO 似然曲面等高线 / 热力图
  const surfaceChartOption = useMemo<EChartsOption>(() => {
    if (!profile || !profile.surface) return {};
    const { a_values, b_values, delta, ridge, mle } = profile.surface;

    // 将 2D delta 矩阵拍平成 [b_idx, a_idx, val]
    const heatmapData: Array<[number, number, number]> = [];
    delta.forEach((row, aIdx) => {
      row.forEach((val, bIdx) => {
        heatmapData.push([bIdx, aIdx, val]);
      });
    });

    const seriesList: Array<Record<string, unknown>> = [
      {
        name: 'Δln L 曲面',
        type: 'heatmap',
        data: heatmapData,
        label: { show: false },
        emphasis: {
          itemStyle: { shadowBlur: 10, shadowColor: 'rgba(0, 0, 0, 0.5)' },
        },
      },
    ];

    const findNearestIndex = (arr: number[], target: number) => {
      if (arr.length === 0) return -1;
      let bestIdx = 0;
      let bestDist = Math.abs(arr[0] - target);
      for (let i = 1; i < arr.length; i++) {
        const d = Math.abs(arr[i] - target);
        if (d < bestDist) {
          bestDist = d;
          bestIdx = i;
        }
      }
      return bestIdx;
    };

    // 山脊线与 MLE 极值点
    if (ridge && ridge.length > 0) {
      seriesList.push({
        name: '似然山脊线',
        type: 'line',
        data: ridge.map((pt) => [
          findNearestIndex(b_values, pt[0]),
          findNearestIndex(a_values, pt[1]),
        ]),
        lineStyle: { color: '#8C2B1D', width: 2, type: 'dashed' },
        symbol: 'none',
        z: 3,
      });
    }

    if (mle) {
      const aIdx = findNearestIndex(a_values, mle[0]);
      const bIdx = findNearestIndex(b_values, mle[1]);
      if (aIdx !== -1 && bIdx !== -1) {
        seriesList.push({
          name: 'MLE 估计点',
          type: 'scatter',
          data: [[bIdx, aIdx]],
          symbol: 'diamond',
          symbolSize: 12,
          itemStyle: { color: '#8C2B1D' },
          z: 4,
          label: {
            show: true,
            formatter: 'MLE',
            position: 'top',
            color: '#8C2B1D',
            fontWeight: 'bold',
          },
        });
      }
    }

    return {
      tooltip: {
        position: 'top',
        formatter: (params: unknown) => {
          const p = params as { data: [number, number, number] };
          if (!p.data) return '';
          const bVal = b_values[p.data[0]];
          const aVal = a_values[p.data[1]];
          const dVal = p.data[2];
          return `a = ${formatScientific(aVal)}<br/>b = ${formatScientific(
            bVal
          )}<br/>Δln L = ${formatScientific(dVal)}`;
        },
      },
      grid: { left: 65, right: 35, top: 30, bottom: 78 },
      xAxis: {
        type: 'category',
        data: b_values.map((v) => formatScientific(v)),
        name: '参数 b',
        nameLocation: 'middle',
        nameGap: 24,
      },
      yAxis: {
        type: 'category',
        data: a_values.map((v) => formatScientific(v)),
        name: '参数 a',
      },
      visualMap: {
        min: -6,
        max: 0,
        calculable: true,
        orient: 'horizontal',
        left: 'center',
        bottom: 0,
        inRange: {
          color: ['#3A506B', '#5A6B28', '#D4C4A8', '#8C2B1D'],
        },
        textStyle: { fontSize: 11 },
      },
      series: seriesList,
    };
  }, [profile]);

  // 4. 单参数剖面似然曲线
  const createProfileCurveOption = (
    param: Profile['parameters'][number]
  ): EChartsOption => {
    const { mle, threshold, interval, curve, parameter } = param;
    const curvePoints = curve.values.map((v, i) => [v, curve.loglik[i]]);

    // 标示端点（端点为 null 时绝不将曲线末端当作端点）
    const markPointData: Array<{
      name: string;
      coord: [number, number];
      value?: string;
      symbol: string;
      symbolSize: number;
      itemStyle: { color: string };
      label: {
        show: boolean;
        position?: 'top' | 'inside';
        formatter: string;
        fontSize?: number;
        color?: string;
      };
    }> = [];
    if (mle != null) {
      markPointData.push({
        name: 'MLE',
        coord: [mle, 0],
        value: `MLE=${formatScientific(mle)}`,
        symbol: 'circle',
        symbolSize: 8,
        itemStyle: { color: '#8C2B1D' },
        label: { show: true, position: 'top', formatter: 'MLE' },
      });
    }

    if (interval.lower != null) {
      markPointData.push({
        name: '下限',
        coord: [interval.lower, threshold],
        symbol: 'pin',
        symbolSize: 22,
        itemStyle: { color: '#2D4A6E' },
        label: { show: true, formatter: 'L', fontSize: 10, color: '#FFF' },
      });
    }

    if (interval.upper != null) {
      markPointData.push({
        name: '上限',
        coord: [interval.upper, threshold],
        symbol: 'pin',
        symbolSize: 22,
        itemStyle: { color: '#2D4A6E' },
        label: { show: true, formatter: 'U', fontSize: 10, color: '#FFF' },
      });
    }

    const graphicItems: Array<{
      type: 'text';
      left?: number;
      right?: number;
      top: number;
      style: { text: string; fill: string; font: string };
    }> = [];
    if (interval.lower == null) {
      graphicItems.push({
        type: 'text',
        left: 65,
        top: 16,
        style: {
          text: `← ${interval.note || '下限不存在'}`,
          fill: '#8C2B1D',
          font: 'bold 12px "Microsoft YaHei", sans-serif',
        },
      });
    }
    if (interval.upper == null) {
      graphicItems.push({
        type: 'text',
        right: 35,
        top: 16,
        style: {
          text: `${interval.note || '上限不存在'} →`,
          fill: '#8C2B1D',
          font: 'bold 12px "Microsoft YaHei", sans-serif',
        },
      });
    }

    return {
      graphic: graphicItems,
      tooltip: {
        trigger: 'axis',
        formatter: (params: unknown) => {
          const arr = params as Array<{ data: [number, number] }>;
          if (!arr || arr.length === 0) return '';
          return `参数 ${parameter}: ${formatScientific(arr[0].data[0])}<br/>相对似然 Δln L: ${formatScientific(
            arr[0].data[1]
          )}`;
        },
      },
      grid: { left: 55, right: 30, top: 30, bottom: 40 },
      xAxis: {
        type: 'value',
        name: `参数 ${parameter}`,
        nameLocation: 'middle',
        nameGap: 24,
        scale: true,
      },
      yAxis: {
        type: 'value',
        name: 'Δln L',
        scale: true,
      },
      series: [
        {
          name: `剖面曲线 ${parameter}`,
          type: 'line',
          data: curvePoints,
          lineStyle: { color: '#2D4A6E', width: 2 },
          symbol: 'none',
          markLine: {
            silent: true,
            data: [{ yAxis: threshold }],
            lineStyle: { color: '#8C2B1D', type: 'dashed', width: 1.5 },
            label: { formatter: `95% 阈值 (${threshold})`, position: 'insideEndTop' },
          },
          markPoint: {
            data: markPointData,
          },
        },
      ],
    };
  };

  // 判别序贯诊断 API 错误
  const preApiErr = preError as ApiError | undefined;
  const isNotRolling = preApiErr?.code === 'not_rolling' || preApiErr?.status === 422;
  const isPreUnavailable =
    preApiErr?.code === 'prequential_unavailable' || preApiErr?.status === 409;

  return (
    <div className="diagnose-page">
      {/* 头部标题与导航 */}
      <header className="page-header">
        <div className="page-kicker">序贯预测质量检验与参数辨识性诊断</div>
        <div className="page-title">
          <span>模型诊断与剖面似然分析</span>
          <div style={{ display: 'flex', gap: '10px' }}>
            <Link to="/modeling" className="btn btn-primary btn-sm">
              新建滚动实验 ＋
            </Link>
          </div>
        </div>
        <div className="ornament">
          <span />
        </div>
      </header>

      {/* ========================================================================= */}
      {/* 第一部分：序贯预测质量诊断 (H3 - Prequential Validation) */}
      {/* ========================================================================= */}
      <section style={{ marginBottom: '40px' }}>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '12px',
            marginBottom: '16px',
            borderBottom: '2px solid var(--rule)',
            paddingBottom: '8px',
          }}
        >
          <h3 className="section-title" style={{ margin: 0, border: 'none', padding: 0 }}>
            <span className="n">甲</span> 序贯预测质量诊断 (Prequential Analysis · H3)
          </h3>

          <div style={{ display: 'flex', alignItems: 'center', gap: '14px', flexWrap: 'wrap' }}>
            {/* 实验选择器 */}
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ fontSize: '13px', color: 'var(--ink-soft)' }}>选择滚动实验：</span>
              <select
                aria-label="选择诊断实验"
                value={expId}
                onChange={(e) => {
                  setSearchParams((prev) => {
                    prev.set('experiment_id', e.target.value);
                    return prev;
                  });
                }}
                className="font-mono"
                style={{
                  background: 'var(--canvas-bg)',
                  border: '1px solid var(--rule)',
                  padding: '4px 8px',
                  fontSize: '13px',
                }}
              >
                {experiments?.map((exp) => (
                  <option key={exp.id} value={exp.id}>
                    实验 #{exp.id} · {exp.dataset} ({exp.mode})
                  </option>
                ))}
              </select>
            </div>

            {/* PLR 参考基准模型切换 */}
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ fontSize: '13px', color: 'var(--ink-soft)' }}>PLR 参考基准：</span>
              <select
                aria-label="选择 PLR 参考基准模型"
                value={referenceModel}
                onChange={(e) => setReferenceModel(e.target.value)}
                className="font-mono"
                style={{
                  background: 'var(--canvas-bg)',
                  border: '1px solid var(--rule)',
                  padding: '4px 8px',
                  fontSize: '13px',
                }}
              >
                <option value="go">GO (默认)</option>
                <option value="mo">MO</option>
                <option value="jm">JM</option>
                <option value="iss">ISS</option>
              </select>
            </div>
          </div>
        </div>

        {/* 加载中状态 */}
        {isPreLoading && (
          <div className="parch-card" style={{ padding: '40px', textAlign: 'center' }}>
            正在读取滚动实验序贯概率分布与校准曲线...
          </div>
        )}

        {/* 422 not_rolling 错误处理与引导 */}
        {isNotRolling && (
          <div className="pitfall" role="alert" data-testid="alert-not-rolling">
            <div className="pitfall-title">诊断需要滚动实验</div>
            <p style={{ margin: '6px 0 12px' }}>
              当前选择的实验为时间顺序留出评测（Holdout），无法生成逐步概率校准图与序贯似然比诊断。
            </p>
            <Link to="/modeling" className="btn btn-primary btn-sm">
              前往建模页创建滚动一步评测 (Rolling Step) 实验 →
            </Link>
          </div>
        )}

        {/* 409 prequential_unavailable 错误处理与引导 */}
        {isPreUnavailable && (
          <div className="pitfall" role="alert" data-testid="alert-prequential-unavailable">
            <div className="pitfall-title">序贯预测分布数据未记录</div>
            <p style={{ margin: '6px 0 12px' }}>
              该实验创建于数据库升级之前，未包含序贯概率积分分布 (u, logpdf) 数据。请重新运行该实验。
            </p>
            <Link to="/modeling" className="btn btn-sm">
              重新运行滚动实验 →
            </Link>
          </div>
        )}

        {/* 其他错误 */}
        {preError && !isNotRolling && !isPreUnavailable && (
          <div className="pitfall" role="alert">
            <div className="pitfall-title">读取序贯诊断数据失败</div>
            <div>{preApiErr?.message || '无法获取序贯诊断记录'}</div>
          </div>
        )}

        {/* 正常数据展示 */}
        {prequential && (
          <>
            {/* 1. 对数似然评估表 */}
            <div style={{ marginBottom: '24px' }}>
              <div style={{ fontSize: '14.5px', fontWeight: 700, marginBottom: '8px', color: 'var(--ink)' }}>
                ① 序贯联合对数似然评估表 (共同评测步数: {prequential.common_steps})
              </div>
              <div className="table-wrap">
                <table className="academic-table" data-testid="loglik-table">
                  <thead>
                    <tr>
                      <th>模型</th>
                      <th className="text-right">评测样本数 (n)</th>
                      <th className="text-right">共同评测步数</th>
                      <th className="text-right">序贯联合对数似然 (ln L)</th>
                      <th>分布说明</th>
                    </tr>
                  </thead>
                  <tbody>
                    {prequential.models.map((m) => (
                      <tr key={m.model}>
                        <td className="font-mono" style={{ fontWeight: 700 }}>
                          {m.model.toUpperCase()}
                        </td>
                        <td className="text-right font-mono">{m.n}</td>
                        <td className="text-right font-mono">{m.log_lik_steps}</td>
                        <td className="text-right font-mono">
                          {m.log_likelihood != null ? (
                            formatScientific(m.log_likelihood)
                          ) : (
                            <span className="null-text">无</span>
                          )}
                        </td>
                        <td style={{ fontSize: '12.5px', color: 'var(--ink-soft)' }}>
                          {m.note || (m.log_likelihood != null ? '拥有完整的条件预测概率分布' : '无（没有预测分布）')}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* 2. u-plot 概率积分校准宫格 */}
            <div style={{ marginBottom: '24px' }}>
              <div style={{ fontSize: '14.5px', fontWeight: 700, marginBottom: '8px', color: 'var(--ink)' }}>
                ② u-plot 概率积分校准分布检验（每个模型独立考察预测分布形状）
              </div>
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))',
                  gap: '16px',
                }}
              >
                {prequential.models
                  .filter((m) => m.u_plot != null)
                  .map((m) => (
                    <div key={m.model} className="chart-card" data-testid={`uplot-${m.model}`}>
                      <div className="chart-header">
                        <span className="chart-no">{m.model.toUpperCase()}</span>
                        <span className="chart-title">
                          D={formatScientific(m.u_plot!.d)}, p={formatScientific(m.u_plot!.p_value)} ({m.u_plot!.direction})
                        </span>
                      </div>
                      <EChart options={createCalibrationPlotOption(m, 'u')} height={200} />
                      <div className="chart-note" style={{ fontSize: '11.5px', color: 'var(--ink-soft)' }}>
                        曲线在对角线上方表示实际间隔普遍短于预测（偏乐观）
                      </div>
                    </div>
                  ))}
              </div>
            </div>

            {/* 3. y-plot 偏差漂移检验 */}
            <div style={{ marginBottom: '24px' }}>
              <div style={{ fontSize: '14.5px', fontWeight: 700, marginBottom: '8px', color: 'var(--ink)' }}>
                ③ y-plot 时间漂移校准检验（检验偏差是否随时间漂移）
              </div>
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))',
                  gap: '16px',
                }}
              >
                {prequential.models
                  .filter((m) => m.y_plot != null)
                  .map((m) => (
                    <div key={m.model} className="chart-card">
                      <div className="chart-header">
                        <span className="chart-no">{m.model.toUpperCase()}</span>
                        <span className="chart-title">
                          D={formatScientific(m.y_plot!.d)}, p={formatScientific(m.y_plot!.p_value)}
                        </span>
                      </div>
                      <EChart options={createCalibrationPlotOption(m, 'y')} height={200} />
                      <div className="chart-note" style={{ fontSize: '11.5px', color: 'var(--ink-soft)' }}>
                        检验偏差是否随时间漂移
                      </div>
                    </div>
                  ))}
              </div>
            </div>

            {/* 4. PLR 优势曲线与终值矩阵 */}
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(420px, 1fr))',
                gap: '20px',
              }}
            >
              {/* PLR 曲线 */}
              <div className="chart-card">
                <div className="chart-header">
                  <span className="chart-no">图 A</span>
                  <span className="chart-title">
                    相对基准 ({prequential.plr.reference.toUpperCase()}) 的累计 ln PLR 曲线
                  </span>
                </div>
                <EChart options={plrChartOption} height={280} />
                <div className="chart-note">
                  曲线上升表示该模型的预测分布优于参考模型；水平虚线为 0 等价线。
                </div>
              </div>

              {/* PLR 终值矩阵热力表 */}
              <div>
                <div className="chart-header" style={{ marginBottom: '8px' }}>
                  <span className="chart-no">表 B</span>
                  <span className="chart-title">模型两两对决 PLR 终值矩阵 (行相对列)</span>
                </div>
                <div className="table-wrap">
                  <table className="academic-table" data-testid="plr-matrix-table">
                    <thead>
                      <tr>
                        <th>行 \ 列</th>
                        {Array.from(new Set(prequential.plr_matrix.map((p) => p.second))).map((m) => (
                          <th key={m} className="text-right font-mono">
                            {m.toUpperCase()}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {Array.from(new Set(prequential.plr_matrix.map((p) => p.first))).map((r) => (
                        <tr key={r}>
                          <td className="font-mono" style={{ fontWeight: 700 }}>
                            {r.toUpperCase()}
                          </td>
                          {Array.from(new Set(prequential.plr_matrix.map((p) => p.second))).map((c) => {
                            if (r === c) {
                              return (
                                <td key={c} className="text-right font-mono" style={{ color: 'var(--rule)' }}>
                                  0.0
                                </td>
                              );
                            }
                            const entry = prequential.plr_matrix.find(
                              (p) => p.first === r && p.second === c
                            );
                            const val = entry?.final;
                            const isPositive = val != null && val > 0;
                            return (
                              <td
                                key={c}
                                className="text-right font-mono"
                                style={{
                                  fontWeight: 700,
                                  color: isPositive ? 'var(--olive)' : 'var(--rubric)',
                                  background: isPositive ? 'var(--wash-olive)' : 'var(--wash)',
                                }}
                              >
                                {val != null ? (val > 0 ? `+${formatScientific(val)}` : formatScientific(val)) : '—'}
                              </td>
                            );
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div style={{ fontSize: '12px', color: 'var(--ink-soft)', marginTop: '6px' }}>
                  注：正值（绿色底）表示行模型预测优于列模型，负值（红色底）表示劣于列模型。
                </div>
              </div>
            </div>
          </>
        )}
      </section>

      {/* ========================================================================= */}
      {/* 第二部分：似然曲面与剖面区间 (Profile Likelihood & Surface) */}
      {/* ========================================================================= */}
      <section style={{ marginBottom: '36px' }}>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '12px',
            marginBottom: '16px',
            borderBottom: '2px solid var(--rule)',
            paddingBottom: '8px',
          }}
        >
          <h3 className="section-title" style={{ margin: 0, border: 'none', padding: 0 }}>
            <span className="n">乙</span> 参数可辨识性与剖面似然分析 (Profile Likelihood)
          </h3>

          <div style={{ display: 'flex', alignItems: 'center', gap: '14px', flexWrap: 'wrap' }}>
            {/* 数据集选择器 */}
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ fontSize: '13px', color: 'var(--ink-soft)' }}>目标数据集：</span>
              <select
                aria-label="选择剖面分析数据集"
                value={datasetName}
                onChange={(e) => {
                  setSearchParams((prev) => {
                    prev.set('dataset', e.target.value);
                    return prev;
                  });
                }}
                className="font-mono"
                style={{
                  background: 'var(--canvas-bg)',
                  border: '1px solid var(--rule)',
                  padding: '4px 8px',
                  fontSize: '13px',
                }}
              >
                {datasets?.map((d) => (
                  <option key={d.name} value={d.name}>
                    {d.name} ({d.n_failures})
                  </option>
                ))}
              </select>
            </div>

            {/* 模型选择器 (GO / JM) */}
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ fontSize: '13px', color: 'var(--ink-soft)' }}>模型：</span>
              <div style={{ display: 'flex', gap: '4px' }}>
                {['go', 'jm'].map((m) => (
                  <button
                    key={m}
                    type="button"
                    className={`btn btn-sm ${profileModel === m ? 'btn-primary' : ''}`}
                    onClick={() => {
                      setSearchParams((prev) => {
                        prev.set('profile_model', m);
                        return prev;
                      });
                    }}
                  >
                    {m.toUpperCase()}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>

        {isProfileLoading && (
          <div className="parch-card" style={{ padding: '40px', textAlign: 'center' }}>
            正在计算剖面似然曲线与高维似然曲面切片...
          </div>
        )}

        {profileError && (
          <div className="pitfall" role="alert">
            <div className="pitfall-title">剖面似然读取失败</div>
            <div>{(profileError as Error)?.message || '无法获取剖面似然数据'}</div>
          </div>
        )}

        {profile && (
          <>
            {/* 1. 剖面区间与 Wald 区间对照表 */}
            <div style={{ marginBottom: '24px' }}>
              <div style={{ fontSize: '14.5px', fontWeight: 700, marginBottom: '8px', color: 'var(--ink)' }}>
                ① 参数 MLE 估计值、剖面似然 95% 区间与 Wald 对称区间对照表
              </div>
              <div className="table-wrap">
                <table className="academic-table" data-testid="profile-table">
                  <thead>
                    <tr>
                      <th>参数</th>
                      <th className="text-right">MLE 点估计</th>
                      <th className="text-right">似然比阈值</th>
                      <th>剖面似然 95% 置信区间</th>
                      <th>Wald 95% 置信区间</th>
                      <th>区间可辨识性审计说明</th>
                    </tr>
                  </thead>
                  <tbody>
                    {profile.parameters.map((p) => {
                      const hasMle = p.mle != null;
                      const hasProfLower = p.interval.lower != null;
                      const hasProfUpper = p.interval.upper != null;
                      return (
                        <tr key={p.parameter} data-testid={`profile-row-${p.parameter}`}>
                          <td className="font-mono" style={{ fontWeight: 700 }}>
                            {p.parameter}
                          </td>
                          <td className="text-right font-mono">
                            {hasMle ? formatScientific(p.mle!) : <span className="null-text">无（上确界在边界）</span>}
                          </td>
                          <td className="text-right font-mono">{p.threshold}</td>
                          <td className="font-mono">
                            [
                            {hasProfLower ? formatScientific(p.interval.lower!) : <span className="null-text">无</span>}
                            ,{' '}
                            {hasProfUpper ? (
                              formatScientific(p.interval.upper!)
                            ) : (
                              <span style={{ color: 'var(--rubric)', fontWeight: 700 }}>
                                无 → ({p.interval.note || '上限不存在'})
                              </span>
                            )}
                            ]
                          </td>
                          <td className="font-mono">
                            [
                            {p.wald.lower != null ? formatScientific(p.wald.lower) : <span className="null-text">无</span>}
                            ,{' '}
                            {p.wald.upper != null ? formatScientific(p.wald.upper) : <span className="null-text">无</span>}
                            ]
                          </td>
                          <td style={{ fontSize: '12.5px', color: 'var(--ink-soft)' }}>
                            {p.notes?.join('；') || p.interval.note || '—'}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            {/* 2. GO 似然曲面等高线图 或 surface_note */}
            <div style={{ marginBottom: '24px' }}>
              <div style={{ fontSize: '14.5px', fontWeight: 700, marginBottom: '8px', color: 'var(--ink)' }}>
                ② 二维对数似然曲面切片 (Likelihood Surface)
              </div>
              {profile.surface ? (
                <div className="chart-card" data-testid="chart-surface">
                  <div className="chart-header">
                    <span className="chart-no">图 C</span>
                    <span className="chart-title">
                      {profile.model.toUpperCase()} 模型似然曲面热力图与似然山脊线 (Ridge)
                    </span>
                  </div>
                  <EChart options={surfaceChartOption} height={320} />
                  <div className="chart-note">
                    热力值表示相对最大似然差 Δln L；虚线标出极大似然山脊路径，菱形点为 MLE 极值。
                  </div>
                </div>
              ) : (
                <div
                  className="parch-card"
                  data-testid="surface-note-card"
                  style={{ padding: '24px', color: 'var(--rubric)', borderLeft: '4px solid var(--rubric)' }}
                >
                  <b>◆ 似然曲面未绘制说明：</b>
                  <div style={{ marginTop: '6px', fontSize: '13.5px', color: 'var(--ink)' }}>
                    {profile.surface_note || '该模型或数据集下似然曲面未收敛或无有限极值。'}
                  </div>
                </div>
              )}
            </div>

            {/* 3. 参数剖面曲线 */}
            <div>
              <div style={{ fontSize: '14.5px', fontWeight: 700, marginBottom: '8px', color: 'var(--ink)' }}>
                ③ 单参数剖面似然曲线检验（阈值线 −1.92 对应 95% 置信界限）
              </div>
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(400px, 1fr))',
                  gap: '16px',
                }}
              >
                {profile.parameters.map((p) => (
                  <div key={p.parameter} className="chart-card" data-testid={`profile-curve-${p.parameter}`}>
                    <div className="chart-header">
                      <span className="chart-no">{p.parameter}</span>
                      <span className="chart-title">
                        参数 {p.parameter} 剖面似然曲线
                        {p.interval.upper == null && (
                          <span style={{ color: 'var(--rubric)', marginLeft: '8px' }}>
                            (上限不存在：{p.interval.note})
                          </span>
                        )}
                      </span>
                    </div>
                    <EChart options={createProfileCurveOption(p)} height={240} />
                    <div className="chart-note" style={{ fontSize: '12px' }}>
                      红色虚线为 95% 置信阈值线（{p.threshold}）。
                      {p.interval.upper == null
                        ? '注意：上限不存在，右侧曲线末端不作为置信端点。'
                        : '剖面曲线与阈值线交点为精确置信界限。'}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}
      </section>
    </div>
  );
};
