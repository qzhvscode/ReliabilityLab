/**
 * 模拟数据，非计算结果！仅用于前端页面排版与功能验证
 * 对应第 6 周（W6）G6.2 可靠性结论卡（H4）模拟数据
 */

import type { Conclusion } from '../types/api';

export const mockSys1ConclusionGo: Conclusion = {
  dataset: 'sys1',
  model: 'go',
  status: 'ok',
  n: 136,
  end_time: 88682,
  censored: false,
  mission: 500,
  target_reliability: 0.9,
  target_intensity: 0.0005,
  quantities: [
    {
      key: 'remaining_failures',
      label: '剩余错误数',
      unit: '个',
      value: 6.92,
      delta: { lower: 2.15, upper: 18.4 },
      bootstrap: { lower: 1.85, upper: 16.9 },
      note: 'a - m(T) 估计',
    },
    {
      key: 'current_intensity',
      label: '当前失效强度',
      unit: '次/cpu_seconds',
      value: 0.000237,
      delta: { lower: 0.000142, upper: 0.000395 },
      bootstrap: { lower: 0.000138, upper: 0.000388 },
      note: 'λ(T) 瞬时强度',
    },
    {
      key: 'mission_reliability',
      label: '任务可靠度 R(Δ|T)',
      unit: '',
      value: 0.888,
      delta: { lower: 0.815, upper: 0.935 },
      bootstrap: { lower: 0.822, upper: 0.938 },
      note: '未来 Δ=500 无失效概率',
    },
    {
      key: 'time_to_target_reliability',
      label: '达到目标可靠度还需测试时间',
      unit: 'cpu_seconds',
      value: 3580,
      delta: { lower: 420, upper: null },
      bootstrap: { lower: 510, upper: 9850 },
      note: '使 R(Δ|T+τ) ≥ 0.9；上限在置信度内发散',
    },
    {
      key: 'time_to_target_intensity',
      label: '达到目标强度还需测试时间',
      unit: 'cpu_seconds',
      value: 0,
      delta: null,
      bootstrap: { lower: 0, upper: 0 },
      note: '已达标：当前失效强度已低于目标阈值 0.0005',
    },
  ],
  bootstrap: {
    b: 200,
    failed: 4,
    seed: 0,
    reliable: true,
    elapsed_s: 1.84,
  },
  assumptions: [
    'NHPP 假设：失效相互独立且服从非齐次泊松过程',
    '排错即时且完美，排除故障时不引入新缺陷',
    '测试剖面与未来运行剖面保持一致',
  ],
  findings: [],
  warnings: [
    '结论卡基于全部观测数据，不参与评测排名。',
  ],
};

export const mockSys1ConclusionJm: Conclusion = {
  dataset: 'sys1',
  model: 'jm',
  status: 'ok',
  n: 136,
  end_time: 88682,
  censored: false,
  mission: 500,
  target_reliability: 0.9,
  target_intensity: null,
  quantities: [
    {
      key: 'remaining_failures',
      label: '剩余错误数',
      unit: '个',
      value: 5.91,
      delta: { lower: 1.92, upper: 15.6 },
      bootstrap: { lower: 1.5, upper: 14.8 },
      note: 'N₀ - n 估计（k 为整数步长，N₀ 为连续极大似然估计）',
    },
    {
      key: 'current_intensity',
      label: '当前失效强度',
      unit: '次/cpu_seconds',
      value: 0.000207,
      delta: { lower: 0.000118, upper: 0.000362 },
      bootstrap: { lower: 0.00011, upper: 0.00035 },
      note: 'φ(N₀ - n)',
    },
    {
      key: 'mission_reliability',
      label: '任务可靠度 R(Δ|T)',
      unit: '',
      value: 0.902,
      delta: { lower: 0.842, upper: 0.941 },
      bootstrap: { lower: 0.848, upper: 0.945 },
      note: '未来 Δ=500 无失效概率',
    },
    {
      key: 'time_to_target_reliability',
      label: '达到目标可靠度还需测试时间',
      unit: 'cpu_seconds',
      value: 0,
      delta: null,
      bootstrap: { lower: 0, upper: 2100 },
      note: '已达标：当前可靠度已达到 R* = 0.9',
    },
  ],
  bootstrap: {
    b: 200,
    failed: 6,
    seed: 0,
    reliable: true,
    elapsed_s: 2.15,
  },
  assumptions: [
    '每个残留缺陷引发失效的瞬时概率相等且彼此独立',
    '排错即时完成且不引入新缺陷',
  ],
  findings: [],
  warnings: [
    'JM 模型在 u-plot 诊断中通常呈现偏乐观倾向，建议结合 GO 模型对照评估。',
  ],
};

export const mockSys1ConclusionMo: Conclusion = {
  dataset: 'sys1',
  model: 'mo',
  status: 'ok',
  n: 136,
  end_time: 88682,
  censored: false,
  mission: 500,
  target_reliability: 0.9,
  target_intensity: null,
  quantities: [
    {
      key: 'remaining_failures',
      label: '剩余错误数',
      unit: '个',
      value: null,
      delta: null,
      bootstrap: null,
      note: '不适用：MO 为无界 NHPP 模型，m(∞) = ∞，不存在有限剩余错误数',
    },
    {
      key: 'current_intensity',
      label: '当前失效强度',
      unit: '次/cpu_seconds',
      value: 0.000485,
      delta: { lower: 0.00031, upper: 0.000758 },
      bootstrap: { lower: 0.000305, upper: 0.00074 },
      note: 'λ(T) 瞬时强度',
    },
    {
      key: 'mission_reliability',
      label: '任务可靠度 R(Δ|T)',
      unit: '',
      value: 0.785,
      delta: { lower: 0.701, upper: 0.852 },
      bootstrap: { lower: 0.71, upper: 0.858 },
      note: '未来 Δ=500 无失效概率',
    },
    {
      key: 'time_to_target_reliability',
      label: '达到目标可靠度还需测试时间',
      unit: 'cpu_seconds',
      value: 41200,
      delta: { lower: 18500, upper: null },
      bootstrap: { lower: 19200, upper: 86000 },
      note: '无界衰减较慢，达到 R*=0.9 需更长测试周期',
    },
  ],
  bootstrap: {
    b: 200,
    failed: 12,
    seed: 0,
    reliable: true,
    elapsed_s: 1.92,
  },
  assumptions: [
    '失效强度随累计期望失效数呈几何指数下降',
    '模型无总缺陷数上界假设，适合长期持续演化软件',
  ],
  findings: [],
  warnings: [
    'MO 模型不包含总错误上限参数，剩余错误数恒记为“不适用”。',
  ],
};

export const mockUnreliableBootstrapConclusion: Conclusion = {
  ...mockSys1ConclusionGo,
  model: 'iss',
  bootstrap: {
    b: 200,
    failed: 58,
    seed: 0,
    reliable: false,
    elapsed_s: 3.41,
  },
  findings: [],
  warnings: [
    'bootstrap 样本中有 29.0% 未能收敛，失败比例超过 20%，区间不可靠',
  ],
};
