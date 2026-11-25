/** 模拟数据，非计算结果 */
import type { Audit, FindingOut, Sensitivity } from '../types/api';

export const mockFindings: FindingOut[] = [
  { code: 'trend', topic: 'trend', level: 'info', model: null, statement: '模拟结论：趋势', method: '模拟依据：统计量', principle: '模拟原理：说明' },
  { code: 'recommendation', topic: 'selection', level: 'info', model: null, statement: '模拟结论：推荐', method: '模拟依据', principle: '模拟原理' },
  { code: 'residual_dependent', topic: 'residual', level: 'notice', model: 'GO', statement: '模拟结论：残差', method: '模拟依据', principle: '模拟原理' },
];

const m = (mae: number | null) => ({ mae, ae: null, mspe: null, rmse: null, r2: null });
export const mockAudit: Audit = {
  dataset: 'ntds', n_train: 26, n_test: 5, tail: 4, best_single: 'GM11',
  members: [{ model: 'GO', n_used: 3, n_total: 5, metrics: m(1) }],
  rows: [
    { approach: 'A', method: 'equal', metrics: m(11.1), n_used: 5, weights: [], note: '' },
    { approach: 'B', method: 'equal', metrics: m(null), n_used: 0, weights: [], note: '模拟备注' },
    { approach: 'C', method: 'equal', metrics: m(13.3), n_used: 5, weights: [], note: '' },
  ],
};
export const mockSensitivity: Sensitivity = {
  dataset: 'sys1', model: 'GO', mission: 1, unit: 'h',
  points: [
    { target: 0.5, wait: 0, lower: null, upper: null, note: '已达标' },
    { target: 0.9, wait: null, lower: null, upper: null, note: '达不到' },
  ],
};
