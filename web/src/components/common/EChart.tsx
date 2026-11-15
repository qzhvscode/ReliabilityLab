/**
 * 羊皮纸墨印风格 ECharts 通用封装组件
 */

import React, { useEffect, useRef } from 'react';
import * as echarts from 'echarts';

export interface EChartProps {
  options: echarts.EChartsOption;
  height?: number | string;
  className?: string;
  onChartReady?: (chart: echarts.ECharts) => void;
}

// 注册羊皮纸主题配色
const PARCHMENT_THEME = {
  color: [
    '#8C2B1D', // 朱砂
    '#2D4A6E', // 靛蓝
    '#5A6B28', // 苔绿
    '#9A5816', // 赭黄
    '#6B2D5C', // 紫檀
    '#3A506B', // 黛青
    '#A83232', // 胭脂
  ],
  backgroundColor: 'transparent',
  textStyle: {
    fontFamily: '"Songti SC", "STSong", "SimSun", "Noto Serif SC", serif',
    color: '#33281B',
  },
  title: {
    textStyle: {
      color: '#33281B',
      fontWeight: 'bold',
    },
    subtextStyle: {
      color: '#6B5A42',
    },
  },
  line: {
    itemStyle: {
      borderWidth: 2,
    },
    lineStyle: {
      width: 2,
    },
    symbolSize: 4,
    symbol: 'circle',
    smooth: false,
  },
  categoryAxis: {
    axisLine: {
      show: true,
      lineStyle: {
        color: '#B5A07A',
      },
    },
    axisTick: {
      show: true,
      lineStyle: {
        color: '#B5A07A',
      },
    },
    axisLabel: {
      show: true,
      color: '#33281B',
      fontFamily: '"IBM Plex Mono", Consolas, monospace',
    },
    splitLine: {
      show: false,
    },
  },
  valueAxis: {
    axisLine: {
      show: true,
      lineStyle: {
        color: '#B5A07A',
      },
    },
    axisTick: {
      show: true,
      lineStyle: {
        color: '#B5A07A',
      },
    },
    axisLabel: {
      show: true,
      color: '#33281B',
      fontFamily: '"IBM Plex Mono", Consolas, monospace',
    },
    splitLine: {
      show: true,
      lineStyle: {
        color: 'rgba(181, 160, 122, 0.35)',
        type: 'dashed',
      },
    },
  },
  tooltip: {
    backgroundColor: 'rgba(255, 250, 236, 0.96)',
    borderColor: '#B5A07A',
    borderWidth: 1,
    padding: [8, 12],
    textStyle: {
      color: '#33281B',
      fontFamily: '"Songti SC", "SimSun", serif',
      fontSize: 13,
    },
  },
  legend: {
    textStyle: {
      color: '#33281B',
      fontFamily: '"Songti SC", "SimSun", serif',
    },
  },
};

// 避免重复注册
try {
  echarts.registerTheme('parchment', PARCHMENT_THEME);
} catch {
  // ignore
}

export const EChart: React.FC<EChartProps> = ({
  options,
  height = 320,
  className = '',
  onChartReady,
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const onChartReadyRef = useRef(onChartReady);
  onChartReadyRef.current = onChartReady;

  useEffect(() => {
    if (!containerRef.current) return;

    // 在无实际尺寸的虚拟 DOM（如 jsdom 测试环境）中，避免启动 canvas 渲染循环
    if (
      typeof window !== 'undefined' &&
      containerRef.current.clientWidth === 0 &&
      containerRef.current.clientHeight === 0
    ) {
      return;
    }

    try {
      const chart = echarts.init(containerRef.current, 'parchment', {
        renderer: 'canvas',
      });
      chartRef.current = chart;
      if (onChartReadyRef.current) {
        onChartReadyRef.current(chart);
      }

      const handleResize = () => {
        chart.resize();
      };
      window.addEventListener('resize', handleResize);

      return () => {
        window.removeEventListener('resize', handleResize);
        chart.dispose();
        chartRef.current = null;
      };
    } catch {
      // 降级处理
    }
  }, []);

  useEffect(() => {
    if (chartRef.current) {
      chartRef.current.setOption(options, true);
    }
  }, [options]);

  return (
    <div
      ref={containerRef}
      style={{ height, width: '100%' }}
      className={`chart-canvas-container ${className}`}
      data-testid="echart-container"
    />
  );
};
