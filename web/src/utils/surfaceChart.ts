/**
 * GO 二维对数似然曲面 ECharts 配置构造器
 *
 * 与后端 validation/profile.py 对齐：
 * - 底层热力图使用 category 网格（横轴 a_values，纵轴 b_values，matrix[bIdx][aIdx]）；
 * - 上层似然山脊线 â(b) 与 MLE 极值点叠加在对齐后的连续数值坐标轴（log / value）上绘制，避免吸附；
 * - 严格过滤超出 [aMin, aMax] × [bMin, bMax] 绘图范围的山脊点，超出部分不画；
 * - visualMap 按 −0.50、−1.92、−3.00 三个置信阈值分段着色。
 */

import type { EChartsOption } from 'echarts';
import type { ProfileSurface } from '../types/api';
import { formatScientific } from './format';

function isGeometricGrid(values: number[]): boolean {
  if (values.length < 3 || values.some((v) => v <= 0)) return false;
  const r0 = values[1] / values[0];
  const r1 = values[2] / values[1];
  return Math.abs(r0 - 1) > 1e-6 && Math.abs(r0 - r1) / Math.max(r0, r1) < 1e-2;
}

function buildOverlayAxisBounds(values: number[]): {
  type: 'log' | 'value';
  min: number;
  max: number;
} {
  const n = values.length;
  const first = values[0];
  const last = values[n - 1];
  if (n === 1) {
    return { type: 'value', min: first - 0.5, max: last + 0.5 };
  }
  if (isGeometricGrid(values)) {
    const stepRatio = Math.pow(last / first, 1 / (n - 1));
    return {
      type: 'log',
      min: first / Math.sqrt(stepRatio),
      max: last * Math.sqrt(stepRatio),
    };
  }
  const step = (last - first) / (n - 1);
  return {
    type: 'value',
    min: first - step / 2,
    max: last + step / 2,
  };
}

export function buildSurfaceChartOption(
  surface: ProfileSurface,
  trace: Array<[number, number]> = [],
  traceActive = false
): EChartsOption {
  const { a_values, b_values, delta, ridge, mle } = surface;
  if (!a_values.length || !b_values.length || !delta.length) {
    return {};
  }

  const aMin = Math.min(...a_values);
  const aMax = Math.max(...a_values);
  const bMin = Math.min(...b_values);
  const bMax = Math.max(...b_values);

  // delta[bIdx][aIdx] -> ECharts heatmap [x=aIdx, y=bIdx, value=Δln L]
  const heatmapData: Array<[number, number, number]> = [];
  delta.forEach((row, bIdx) => {
    if (bIdx >= b_values.length) return;
    row.forEach((val, aIdx) => {
      if (aIdx >= a_values.length) return;
      if (Number.isFinite(val)) {
        heatmapData.push([aIdx, bIdx, val]);
      }
    });
  });

  // 严格过滤超出绘图范围 [aMin, aMax] × [bMin, bMax] 的山脊点，超出部分不画
  const validRidgeCoords: Array<[number, number]> = [];
  if (ridge && ridge.length > 0) {
    ridge.forEach(([bVal, aVal]) => {
      if (
        Number.isFinite(aVal) &&
        Number.isFinite(bVal) &&
        aVal >= aMin &&
        aVal <= aMax &&
        bVal >= bMin &&
        bVal <= bMax
      ) {
        validRidgeCoords.push([aVal, bVal]);
      }
    });
  }

  const xOverlay = buildOverlayAxisBounds(a_values);
  const yOverlay = buildOverlayAxisBounds(b_values);

  const seriesList: NonNullable<EChartsOption['series']> = [
    {
      name: 'Δln L 曲面',
      type: 'heatmap',
      xAxisIndex: 0,
      yAxisIndex: 0,
      data: heatmapData,
      progressive: 0,
      label: { show: false },
      emphasis: {
        itemStyle: { shadowBlur: 10, shadowColor: 'rgba(0, 0, 0, 0.5)' },
      },
    },
  ];

  if (validRidgeCoords.length > 0) {
    seriesList.push({
      name: '似然山脊线',
      type: 'line',
      xAxisIndex: 1,
      yAxisIndex: 1,
      data: validRidgeCoords,
      lineStyle: { color: '#FFFFFF', width: 2.2, type: 'dashed' },
      itemStyle: { color: '#FFFFFF' },
      symbol: 'none',
      z: 3,
    });
  }

  if (
    !traceActive &&
    mle &&
    mle.length >= 2 &&
    Number.isFinite(mle[0]) &&
    Number.isFinite(mle[1]) &&
    mle[0] >= aMin &&
    mle[0] <= aMax &&
    mle[1] >= bMin &&
    mle[1] <= bMax
  ) {
    seriesList.push({
      name: 'MLE 估计点',
      type: 'scatter',
      xAxisIndex: 1,
      yAxisIndex: 1,
      data: [[mle[0], mle[1]]],
      symbol: 'diamond',
      symbolSize: 13,
      itemStyle: { color: '#FFFFFF', borderColor: '#33281B', borderWidth: 1.5 },
      z: 4,
      label: {
        show: true,
        formatter: 'MLE',
        position: 'top',
        color: '#FFFFFF',
        textBorderColor: '#33281B',
        textBorderWidth: 2,
        fontWeight: 'bold',
      },
    });
  }

  const visibleTrace = trace.map(([a, b]) =>
    a >= aMin && a <= aMax && b >= bMin && b <= bMax ? [a, b] : null
  );
  if (visibleTrace.some(Boolean)) {
    seriesList.push({
      name: '求解轨迹',
      type: 'line',
      xAxisIndex: 1,
      yAxisIndex: 1,
      data: visibleTrace,
      showSymbol: true,
      symbolSize: 8,
      lineStyle: { color: '#FFE066', width: 3 },
      itemStyle: { color: '#FFE066', borderColor: '#33281B', borderWidth: 1 },
      z: 5,
    });
  }

  return {
    tooltip: {
      position: 'top',
      formatter: (params: unknown) => {
        const p = params as {
          seriesName?: string;
          seriesType?: string;
          data?: number[];
        };
        if (!p.data) return '';
        if (p.seriesType === 'scatter') {
          return `<b>MLE 极大似然点</b><br/>a = ${formatScientific(mle?.[0])}<br/>b = ${formatScientific(mle?.[1])}`;
        }
        if (p.seriesName === '求解轨迹') {
          return '求解轨迹 · a = ' + formatScientific(p.data[0]) + ', b = ' + formatScientific(p.data[1]);
        }
        if (p.seriesType === 'line') {
          return `<b>似然山脊 â(b)</b><br/>a = ${formatScientific(p.data[0])}<br/>b = ${formatScientific(p.data[1])}`;
        }
        const aVal = a_values[p.data[0]];
        const bVal = b_values[p.data[1]];
        return `a = ${formatScientific(aVal)}<br/>b = ${formatScientific(bVal)}<br/>Δln L = ${formatScientific(
          p.data[2]
        )}`;
      },
    },
    grid: { left: 78, right: 35, top: 28, bottom: 78 },
    xAxis: [
      {
        type: 'category',
        data: a_values.map((v) => formatScientific(v)),
        name: '参数 a',
        nameLocation: 'middle',
        nameGap: 24,
      },
      {
        type: xOverlay.type,
        min: xOverlay.min,
        max: xOverlay.max,
        show: false,
      },
    ],
    yAxis: [
      {
        type: 'category',
        data: b_values.map((v) => formatScientific(v)),
        name: '参数 b',
      },
      {
        type: yOverlay.type,
        min: yOverlay.min,
        max: yOverlay.max,
        show: false,
      },
    ],
    visualMap: {
      type: 'piecewise',
      orient: 'horizontal',
      left: 'center',
      bottom: 0,
      seriesIndex: 0,
      pieces: [
        { gte: -0.5, label: '≥ −0.50', color: '#8C2B1D' },
        { gte: -1.92, lt: -0.5, label: '−1.92 ~ −0.50（一维 95%）', color: '#C97B42' },
        { gte: -3.0, lt: -1.92, label: '−3.00 ~ −1.92（二维 95% 联合区域）', color: '#7D8C54' },
        { lt: -3.0, label: '< −3.00', color: '#2D4A6E' },
      ],
      textStyle: { fontSize: 11 },
    },
    series: seriesList,
  };
}
