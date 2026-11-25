/** 模拟数据，非计算结果 */
import type { FindingOut } from '../types/api';

export const mockFindings: FindingOut[] = [
  { code: 'trend', topic: 'trend', level: 'info', model: null, statement: '模拟结论：趋势', method: '模拟依据：统计量', principle: '模拟原理：说明' },
  { code: 'recommendation', topic: 'selection', level: 'info', model: null, statement: '模拟结论：推荐', method: '模拟依据', principle: '模拟原理' },
  { code: 'residual_dependent', topic: 'residual', level: 'notice', model: 'GO', statement: '模拟结论：残差', method: '模拟依据', principle: '模拟原理' },
];
