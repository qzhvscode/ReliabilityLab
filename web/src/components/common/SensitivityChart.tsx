/** 还需测试时间随目标可靠度的变化；达不到的点断开，不补值。 */
import React, { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import type { EChartsOption } from 'echarts';
import { api } from '../../api/client';
import { EChart } from './EChart';

export const SensitivityChart: React.FC<{ dataset: string; model: string; mission: number }> = ({ dataset, model, mission }) => {
  const [open, setOpen] = useState(false);
  const { data, error, isLoading } = useQuery({
    queryKey: ['sensitivity', dataset, model, mission],
    queryFn: () => api.getSensitivity(dataset, model, mission),
    enabled: open,
  });
  const option = useMemo<EChartsOption>(() => {
    if (!data) return {};
    const line = (key: 'wait' | 'lower' | 'upper') => data.points.map((p) => [p.target, p[key]]);
    return {
      tooltip: { trigger: 'axis' },
      legend: { top: 0 },
      grid: { left: 70, right: 24, top: 36, bottom: 44 },
      xAxis: { type: 'value', name: '目标可靠度 R*', nameLocation: 'middle', nameGap: 28, min: 0.5, max: 1 },
      yAxis: { type: 'value', name: `还需测试 (${data.unit})` },
      series: [
        { name: '点估计', type: 'line', data: line('wait'), connectNulls: false, showSymbol: true, symbolSize: 4 },
        { name: 'delta 下限', type: 'line', data: line('lower'), connectNulls: false, showSymbol: false, lineStyle: { type: 'dashed' } },
        { name: 'delta 上限', type: 'line', data: line('upper'), connectNulls: false, showSymbol: false, lineStyle: { type: 'dashed' } },
      ],
    };
  }, [data]);
  return (
    <div style={{ marginTop: 12 }} className="no-print-toggle">
      <button type="button" className="btn btn-sm" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? '收起' : '查看'}：还需测试时间随 R* 的变化
      </button>
      {open && isLoading && <div>正在计算...</div>}
      {open && error && <div className="pitfall" role="alert">{(error as Error).message}</div>}
      {open && data && (
        <div className="chart-card" data-testid={`sensitivity-${model.toLowerCase()}`}>
          <EChart options={option} height={280} />
          <div className="chart-note">
            每个点由同一次拟合得到。已达标的点为 0 且没有 delta 区间；达不到的点断开。达不到的目标共 {data.points.filter((p) => p.wait == null).length} 个。
          </div>
        </div>
      )}
    </div>
  );
};
