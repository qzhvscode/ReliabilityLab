/**
 * 术语说明：悬停或聚焦时显示。只解释概念，不写任何针对当前数据的结论。
 * 内容依据 docs/model-spec/。说明文字放在属性里，不进入正文文本。
 */

import React from 'react';

export const TERMS = {
  ae: '平均相对误差：各点 |实测 − 预测| / 实测 的平均。实测为 0 的点不计入，并单独计数（教材式 6.2）。',
  mspe: '教材式 6.3：(1/n)·√Σ(相对误差²)。注意它与常见的 RMSPE 定义不同。',
  laplace: 'Laplace 趋势检验：u 显著为负表示失效间隔在变长（可靠性增长），显著为正表示退化。',
  aic: '赤池信息量：−2lnL + 2k，越小越好。只能在同一份观测、同一类似然之间比较：ARIMA 的似然建立在间隔序列上，不能与 JM、GO、MO、ISS 比。衡量拟合而不是预测。',
  uplot: '把每步预测分布在实测处的累积概率 u 与均匀分布比较，看预测分布是否整体偏乐观或偏悲观。',
  yplot: '对 u 做变换后按时间累计，看预测偏差是否随时间漂移。',
  plr: '序贯似然比：累计比较两个模型给实测值的预测密度。终值为正，说明该模型的预测分布优于参考模型。',
  profile: '固定一个参数、对其余参数取最优后得到的似然。区间可以不对称，端点也可能不存在。',
  delta: '用参数协方差和梯度做一阶近似得到的区间，假设估计近似服从正态分布。',
  bootstrap: '用拟合出的模型按原观测方式模拟多组数据并重新拟合，取分位数作为区间。假设模型本身正确。',
} as const;

export type TermKey = keyof typeof TERMS;

export const Term: React.FC<{ k: TermKey }> = ({ k }) => (
  <span className="term-tip" tabIndex={0} role="note" aria-label={TERMS[k]} data-tip={TERMS[k]} />
);
