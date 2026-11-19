/**
 * 单参数剖面似然曲线 ECharts 配置构造器
 *
 * 与后端 ProfileParameter 契约对齐：
 * - 纵轴绘制绝对对数似然 ln L；
 * - 只要 loglik_max 不为 null，即在 y = loglik_max - threshold 处绘制 95% 阈值线
 *   （包括 mle 为 null、上确界在边界上的情形）；
 * - MLE 标记位于 [mle, loglik_max]，区间下限 L / 上限 U 标记位于对应交点；
 * - 端点为 null 时绝不将曲线末点标为端点。
 */

import type { EChartsOption } from 'echarts';
import type { ProfileParameter } from '../types/api';
import { formatScientific } from './format';

export function buildProfileCurveOption(param: ProfileParameter): EChartsOption {
  const { mle, loglik_max, threshold, interval, curve, parameter } = param;
  const cutoff = loglik_max != null ? loglik_max - threshold : null;
  const curvePoints: Array<[number, number | null]> = curve.values.map((v, i) => [
    v,
    curve.loglik[i] ?? null,
  ]);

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

  if (mle != null && loglik_max != null) {
    markPointData.push({
      name: 'MLE',
      coord: [mle, loglik_max],
      value: `MLE=${formatScientific(mle)}`,
      symbol: 'circle',
      symbolSize: 8,
      itemStyle: { color: '#8C2B1D' },
      label: { show: true, position: 'top', formatter: 'MLE' },
    });
  }

  if (interval.lower != null && cutoff != null) {
    markPointData.push({
      name: '下限',
      coord: [interval.lower, cutoff],
      symbol: 'pin',
      symbolSize: 22,
      itemStyle: { color: '#2D4A6E' },
      label: { show: true, formatter: 'L', fontSize: 10, color: '#FFF' },
    });
  }

  if (interval.upper != null && cutoff != null) {
    markPointData.push({
      name: '上限',
      coord: [interval.upper, cutoff],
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
      left: 72,
      top: 10,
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
      right: 32,
      top: 10,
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
        const arr = (Array.isArray(params) ? params : [params]) as Array<{
          data?: [number, number | null];
        }>;
        const point = arr.find((item) => Array.isArray(item?.data));
        if (!point?.data) return '';
        const [xVal, yVal] = point.data;
        return `参数 ${parameter}: ${formatScientific(xVal)}<br/>对数似然 ln L: ${
          yVal != null ? formatScientific(yVal) : '无（不可行）'
        }`;
      },
    },
    grid: { left: 68, right: 32, top: 38, bottom: 42 },
    xAxis: {
      type: 'value',
      name: `参数 ${parameter}`,
      nameLocation: 'middle',
      nameGap: 24,
      scale: true,
    },
    yAxis: {
      type: 'value',
      name: 'ln L',
      scale: true,
    },
    series: [
      {
        name: `剖面曲线 ${parameter}`,
        type: 'line',
        data: curvePoints,
        connectNulls: false,
        lineStyle: { color: '#2D4A6E', width: 2 },
        symbol: 'none',
        ...(cutoff != null
          ? {
              markLine: {
                silent: true,
                symbol: 'none',
                data: [{ yAxis: cutoff }],
                lineStyle: { color: '#8C2B1D', type: 'dashed', width: 1.5 },
                label: {
                  formatter: `95% 阈值 (${formatScientific(cutoff)})`,
                  position: 'insideEndTop',
                },
              },
            }
          : {}),
        markPoint: {
          data: markPointData,
        },
      },
    ],
  };
}
