/**
 * 模拟数据，非计算结果！仅用于前端页面排版与功能验证
 * 对应第 6 周（W6）G6.1 模型对比与预测诊断接口模拟数据
 */

import type { Comparison, Prequential, Profile } from '../types/api';

// 1. 模拟滚动实验对比数据 (sys1, id=1)
export const mockSys1Comparison: Comparison = {
  experiment_id: 1,
  mode: 'rolling',
  scopes: {
    all: {
      indices: Array.from({ length: 68 }, (_, i) => 69 + i),
      models: [
        {
          model: 'go',
          rank: 1,
          n_used: 68,
          metrics: { mae: 215.4, ae: 12.3, mspe: 58240, rmse: 241.3, r2: 0.812 },
          reason: null,
        },
        {
          model: 'mo',
          rank: 2,
          n_used: 68,
          metrics: { mae: 228.1, ae: 15.6, mspe: 61400, rmse: 247.8, r2: 0.795 },
          reason: null,
        },
        {
          model: 'jm',
          rank: 3,
          n_used: 68,
          metrics: { mae: 245.0, ae: 18.2, mspe: 69200, rmse: 263.1, r2: 0.751 },
          reason: null,
        },
        {
          model: 'iss',
          rank: 4,
          n_used: 68,
          metrics: { mae: 260.5, ae: -22.1, mspe: 74100, rmse: 272.2, r2: 0.724 },
          reason: null,
        },
        {
          model: 'arima',
          rank: 5,
          n_used: 68,
          // R² 为负，测试柱状图向下画不截断坐标轴
          metrics: { mae: 310.2, ae: 35.4, mspe: 98500, rmse: 313.8, r2: -0.152 },
          reason: null,
        },
        {
          model: 'bp',
          rank: null,
          n_used: 0,
          metrics: { mae: null, ae: null, mspe: null, rmse: null, r2: null },
          reason: '滚动步优化发散，有效样本不足',
        },
      ],
      cumulative_abs_error: [
        {
          model: 'go',
          values: Array.from({ length: 68 }, (_, i) => 15 + i * 3.1 + Math.sin(i) * 2),
        },
        {
          model: 'mo',
          values: Array.from({ length: 68 }, (_, i) => 18 + i * 3.3 + Math.cos(i) * 3),
        },
        {
          model: 'jm',
          // 含有 null 断开连线，不连过去
          values: Array.from({ length: 68 }, (_, i) =>
            i === 20 || i === 21 ? null : 22 + i * 3.5 + Math.sin(i * 0.5) * 4
          ),
        },
        {
          model: 'iss',
          values: Array.from({ length: 68 }, (_, i) => 25 + i * 3.8 + Math.cos(i * 0.8) * 5),
        },
        {
          model: 'arima',
          values: Array.from({ length: 68 }, (_, i) => 30 + i * 4.5 + Math.sin(i * 0.2) * 6),
        },
      ],
    },
    common: {
      indices: Array.from({ length: 66 }, (_, i) => 69 + i),
      models: [
        {
          model: 'go',
          rank: 1,
          n_used: 66,
          metrics: { mae: 212.1, ae: 11.8, mspe: 57400, rmse: 239.5, r2: 0.816 },
        },
        {
          model: 'mo',
          rank: 2,
          n_used: 66,
          metrics: { mae: 225.4, ae: 14.9, mspe: 60800, rmse: 246.5, r2: 0.798 },
        },
        {
          model: 'jm',
          rank: 3,
          n_used: 66,
          metrics: { mae: 241.0, ae: 17.5, mspe: 68100, rmse: 260.9, r2: 0.755 },
        },
        {
          model: 'iss',
          rank: 4,
          n_used: 66,
          metrics: { mae: 258.0, ae: -21.4, mspe: 73500, rmse: 271.1, r2: 0.728 },
        },
        {
          model: 'arima',
          rank: 5,
          n_used: 66,
          metrics: { mae: 308.0, ae: 34.2, mspe: 97600, rmse: 312.4, r2: -0.145 },
        },
        {
          model: 'bp',
          rank: null,
          n_used: 0,
          metrics: { mae: null, ae: null, mspe: null, rmse: null, r2: null },
          reason: '在共同评测步缺失数据点',
        },
      ],
      cumulative_abs_error: [
        {
          model: 'go',
          values: Array.from({ length: 66 }, (_, i) => 14 + i * 3.0),
        },
        {
          model: 'mo',
          values: Array.from({ length: 66 }, (_, i) => 17 + i * 3.2),
        },
        {
          model: 'jm',
          values: Array.from({ length: 66 }, (_, i) => 21 + i * 3.4),
        },
        {
          model: 'iss',
          values: Array.from({ length: 66 }, (_, i) => 24 + i * 3.7),
        },
        {
          model: 'arima',
          values: Array.from({ length: 66 }, (_, i) => 29 + i * 4.4),
        },
      ],
    },
    comparable: {
      indices: Array.from({ length: 60 }, (_, i) => 69 + i),
      models: [
        {
          model: 'go',
          rank: 1,
          n_used: 60,
          metrics: { mae: 208.5, ae: 10.5, mspe: 56100, rmse: 236.8, r2: 0.822 },
        },
        {
          model: 'mo',
          rank: 2,
          n_used: 60,
          metrics: { mae: 221.0, ae: 13.8, mspe: 59500, rmse: 243.9, r2: 0.803 },
        },
        {
          model: 'jm',
          rank: 3,
          n_used: 60,
          metrics: { mae: 238.2, ae: 16.2, mspe: 67200, rmse: 259.2, r2: 0.760 },
        },
        {
          model: 'iss',
          rank: 4,
          n_used: 60,
          metrics: { mae: 254.1, ae: -20.1, mspe: 72100, rmse: 268.5, r2: 0.732 },
        },
        {
          model: 'arima',
          rank: null,
          n_used: 60,
          metrics: { mae: 302.5, ae: 33.0, mspe: 96000, rmse: 309.8, r2: -0.138 },
          reason: '时序模型不满足严格同分布物理假设',
        },
      ],
      cumulative_abs_error: [
        {
          model: 'go',
          values: Array.from({ length: 60 }, (_, i) => 13 + i * 2.9),
        },
        {
          model: 'mo',
          values: Array.from({ length: 60 }, (_, i) => 16 + i * 3.1),
        },
        {
          model: 'jm',
          values: Array.from({ length: 60 }, (_, i) => 20 + i * 3.3),
        },
        {
          model: 'iss',
          values: Array.from({ length: 60 }, (_, i) => 23 + i * 3.6),
        },
      ],
    },
  },
  excluded: [
    {
      model: 'bp',
      coverage: 0.147,
      reason: '滚动步拟合优化多次停机，有效评测覆盖率仅 14.7%，低于 50% 准入门槛',
    },
  ],
  residual_tests: [
    {
      model: 'go',
      n: 68,
      mean: 0.082,
      std: 1.04,
      skewness: 0.12,
      ljung_box_p: 0.435,
      ljung_box_lag: 10,
      runs_z: 0.32,
      note: null,
    },
    {
      model: 'mo',
      n: 68,
      mean: -0.065,
      std: 1.08,
      skewness: -0.15,
      ljung_box_p: 0.392,
      ljung_box_lag: 10,
      runs_z: -0.45,
      note: null,
    },
    {
      model: 'jm',
      n: 68,
      mean: 0.142,
      std: 1.15,
      skewness: 0.28,
      ljung_box_p: 0.280,
      ljung_box_lag: 10,
      runs_z: 0.88,
      note: null,
    },
    {
      model: 'iss',
      n: 68,
      mean: -0.210,
      std: 1.22,
      skewness: -0.35,
      ljung_box_p: 0.195,
      ljung_box_lag: 10,
      runs_z: -1.02,
      note: null,
    },
    {
      model: 'arima',
      n: 68,
      mean: 0.320,
      std: 1.45,
      skewness: 0.48,
      ljung_box_p: 0.021,
      ljung_box_lag: 10,
      runs_z: 2.15,
      note: null,
    },
    {
      model: 'bp',
      n: 10,
      mean: null,
      std: null,
      skewness: null,
      ljung_box_p: null,
      ljung_box_lag: null,
      runs_z: null,
      note: '样本量不足，残差白噪声检验不适用',
    },
  ],
};

// 2. 模拟预测质量诊断数据 (sys1, id=1)
export const mockSys1Prequential: Prequential = {
  experiment_id: 1,
  common_steps: 68,
  models: [
    {
      model: 'go',
      n: 68,
      log_likelihood: -452.3,
      log_lik_steps: 68,
      u_plot: {
        n: 68,
        d: 0.118,
        p_value: 0.284,
        direction: '偏乐观',
        points: [
          [0.05, 0.08],
          [0.15, 0.22],
          [0.28, 0.35],
          [0.42, 0.52],
          [0.60, 0.71],
          [0.78, 0.85],
          [0.92, 0.97],
          [1.0, 1.0],
        ],
      },
      y_plot: {
        n: 68,
        d: 0.095,
        p_value: 0.45,
        points: [
          [0.1, 0.12],
          [0.25, 0.28],
          [0.45, 0.47],
          [0.65, 0.68],
          [0.85, 0.87],
          [1.0, 1.0],
        ],
      },
      note: null,
    },
    {
      model: 'mo',
      n: 68,
      log_likelihood: -458.1,
      log_lik_steps: 68,
      u_plot: {
        n: 68,
        d: 0.142,
        p_value: 0.165,
        direction: '偏悲观',
        points: [
          [0.08, 0.04],
          [0.22, 0.16],
          [0.38, 0.31],
          [0.55, 0.48],
          [0.72, 0.65],
          [0.88, 0.81],
          [1.0, 1.0],
        ],
      },
      y_plot: {
        n: 68,
        d: 0.108,
        p_value: 0.38,
        points: [
          [0.12, 0.1],
          [0.3, 0.27],
          [0.5, 0.46],
          [0.7, 0.68],
          [0.9, 0.88],
          [1.0, 1.0],
        ],
      },
      note: null,
    },
    {
      model: 'jm',
      n: 68,
      log_likelihood: -465.7,
      log_lik_steps: 68,
      u_plot: {
        n: 68,
        d: 0.185,
        p_value: 0.048,
        direction: '偏乐观',
        points: [
          [0.08, 0.18],
          [0.25, 0.42],
          [0.45, 0.68],
          [0.65, 0.82],
          [0.85, 0.94],
          [1.0, 1.0],
        ],
      },
      y_plot: {
        n: 68,
        d: 0.12,
        p_value: 0.26,
        points: [
          [0.1, 0.14],
          [0.3, 0.36],
          [0.5, 0.57],
          [0.7, 0.76],
          [0.9, 0.93],
          [1.0, 1.0],
        ],
      },
      note: null,
    },
    {
      model: 'bp',
      n: 68,
      log_likelihood: null,
      log_lik_steps: 0,
      u_plot: null,
      y_plot: null,
      note: '无（没有预测分布）',
    },
  ],
  plr: {
    reference: 'go',
    curves: [
      {
        model: 'mo',
        steps: [10, 20, 30, 40, 50, 60, 68],
        values: [-0.4, -1.1, -0.9, -1.6, -2.2, -1.9, -2.4],
      },
      {
        model: 'jm',
        steps: [10, 20, 30, 40, 50, 60, 68],
        values: [-1.2, -2.1, -3.5, -4.8, -5.9, -6.5, -7.4],
      },
    ],
  },
  plr_matrix: [
    { first: 'go', second: 'mo', final: 2.4 },
    { first: 'go', second: 'jm', final: 7.4 },
    { first: 'mo', second: 'go', final: -2.4 },
    { first: 'mo', second: 'jm', final: 5.0 },
    { first: 'jm', second: 'go', final: -7.4 },
    { first: 'jm', second: 'mo', final: -5.0 },
  ],
};

// 3. 模拟 GO 似然曲面与剖面区间 (sys1)
export const mockSys1ProfileGo: Profile = {
  dataset: 'sys1',
  model: 'go',
  n: 136,
  parameters: [
    {
      parameter: 'a',
      mle: 142.3,
      threshold: -1.92,
      interval: { lower: 132.5, upper: 158.2, note: null },
      wald: { lower: 130.1, upper: 154.5 },
      curve: {
        values: [120, 125, 130, 135, 140, 142.3, 145, 150, 155, 160, 165],
        loglik: [-6.5, -4.2, -2.4, -0.9, -0.1, 0.0, -0.2, -1.1, -2.1, -3.8, -5.9],
      },
      notes: ['对数似然剖面平滑，单峰可辨识，95% 置信界限良好收敛'],
    },
    {
      parameter: 'b',
      mle: 0.00035,
      threshold: -1.92,
      // upper 为 null，测试箭头与 note 显示，严禁以曲线末点作为端点
      interval: { lower: 0.00028, upper: null, note: '上限不存在：似然山脊' },
      wald: { lower: 0.00026, upper: 0.00044 },
      curve: {
        values: [0.0001, 0.0002, 0.0003, 0.00035, 0.0004, 0.0005, 0.0006],
        loglik: [-5.2, -2.1, -0.4, 0.0, -0.3, -1.2, -1.8],
      },
      notes: ['高参数区似然衰减极其平缓，呈现经典两参数模型山脊特性'],
    },
  ],
  surface: {
    a_values: [120, 130, 140, 150, 160],
    b_values: [0.0001, 0.0002, 0.0003, 0.0004, 0.0005],
    // delta[bIdx][aIdx]：对应 b × a 网格
    delta: [
      [-6.0, -4.5, -3.5, -2.5, -1.7], // b=0.0001（山脊在 a>160 处，超出绘图范围）
      [-4.2, -2.4, -1.5, -0.4, -0.8], // b=0.0002
      [-3.1, -1.2, -0.2, -0.6, -1.8], // b=0.0003（近 MLE 峰值区）
      [-3.8, -1.6, -0.3, -1.4, -2.8], // b=0.0004
      [-5.5, -3.2, -1.9, -2.9, -4.5], // b=0.0005
    ],
    // [b, â(b)]：b=0.0001 时 â=210 超出 a_values 上限 160，前端不得绘制越界点
    ridge: [
      [0.0001, 210],
      [0.0002, 154],
      [0.0003, 142.3],
      [0.0004, 136],
      [0.0005, 131],
    ],
    mle: [142.3, 0.00035],
  },
  surface_note: null,
};

// 4. 模拟 HPP 数据剖面（测试 surface=null 且显示 surface_note）
export const mockHppProfile: Profile = {
  dataset: 'hpp_sample',
  model: 'go',
  n: 50,
  parameters: [
    {
      parameter: 'a',
      mle: null,
      threshold: -1.92,
      interval: { lower: null, upper: null, note: '无有限上确界' },
      wald: { lower: null, upper: null },
      curve: { values: [50, 100, 200], loglik: [-0.01, -0.01, -0.01] },
      notes: ['无有限 MLE 点'],
    },
  ],
  surface: null,
  surface_note:
    '纯齐次泊松过程（HPP）数据：故障强度恒定，GO 饱和参数 a 趋于无穷大，似然曲面无极值。',
};
