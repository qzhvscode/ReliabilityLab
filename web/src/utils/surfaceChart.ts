/**
 * GO 二维对数似然曲面 ECharts 配置构造器
 *
 * 与后端 validation/profile.py 对齐：
 * - xAxis 为参数 a_values，yAxis 为参数 b_values；
 * - delta[bIdx][aIdx] 为相对于 MLE 峰值的 Δln L；
 * - ridge 为 [b, a_hat(b)] 序列，严格过滤超出 [aMin, aMax] × [bMin, bMax] 绘图范围的点；
 * - 颜色映射按 -0.50、-1.92、-3.00 三个等高线阈值分段着色。
 */

import type { EChartsOption } from 'echarts';
import type { ProfileSurface } from '../types/api';
import { formatScientific } from './format';

const findNearestIndex = (arr: number[], target: number): number => {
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

export function buildSurfaceChartOption(surface: ProfileSurface): EChartsOption {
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

  // 严格过滤超出绘图范围 [aMin, aMax] × [bMin, bMax] 的山脊点，绝不夹逼到边缘绘制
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
        const aIdx = findNearestIndex(a_values, aVal);
        const bIdx = findNearestIndex(b_values, bVal);
        if (aIdx !== -1 && bIdx !== -1) {
          validRidgeCoords.push([aIdx, bIdx]);
        }
      }
    });
  }

  const seriesList: NonNullable<EChartsOption['series']> = [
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

  if (validRidgeCoords.length > 0) {
    seriesList.push({
      name: '似然山脊线',
      type: 'line',
      data: validRidgeCoords,
      lineStyle: { color: '#FFFFFF', width: 2.2, type: 'dashed' },
      itemStyle: { color: '#FFFFFF' },
      symbol: 'none',
      z: 3,
    });
  }

  if (
    mle &&
    Number.isFinite(mle[0]) &&
    Number.isFinite(mle[1]) &&
    mle[0] >= aMin &&
    mle[0] <= aMax &&
    mle[1] >= bMin &&
    mle[1] <= bMax
  ) {
    const aIdx = findNearestIndex(a_values, mle[0]);
    const bIdx = findNearestIndex(b_values, mle[1]);
    if (aIdx !== -1 && bIdx !== -1) {
      seriesList.push({
        name: 'MLE 估计点',
        type: 'scatter',
        data: [[aIdx, bIdx]],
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
        const aVal = a_values[p.data[0]];
        const bVal = b_values[p.data[1]];
        if (p.seriesType === 'scatter') {
          return `<b>MLE 极大似然点</b><br/>a = ${formatScientific(mle?.[0])}<br/>b = ${formatScientific(mle?.[1])}`;
        }
        if (p.seriesType === 'line') {
          return `<b>似然山脊 â(b)</b><br/>a ≈ ${formatScientific(aVal)}<br/>b ≈ ${formatScientific(bVal)}`;
        }
        return `a = ${formatScientific(aVal)}<br/>b = ${formatScientific(bVal)}<br/>Δln L = ${formatScientific(
          p.data[2]
        )}`;
      },
    },
    grid: { left: 78, right: 35, top: 28, bottom: 78 },
    xAxis: {
      type: 'category',
      data: a_values.map((v) => formatScientific(v)),
      name: '参数 a',
      nameLocation: 'middle',
      nameGap: 24,
    },
    yAxis: {
      type: 'category',
      data: b_values.map((v) => formatScientific(v)),
      name: '参数 b',
    },
    visualMap: {
      type: 'piecewise',
      orient: 'horizontal',
      left: 'center',
      bottom: 0,
      seriesIndex: 0,
      pieces: [
        { gte: -0.5, label: '≥ -0.50', color: '#8C2B1D' },
        { gte: -1.92, lt: -0.5, label: '-1.92 ~ -0.50 (95%)', color: '#C97B42' },
        { gte: -3.0, lt: -1.92, label: '-3.00 ~ -1.92', color: '#7D8C54' },
        { lt: -3.0, label: '< -3.00', color: '#2D4A6E' },
      ],
      textStyle: { fontSize: 11 },
    },
    series: seriesList,
  };
}
