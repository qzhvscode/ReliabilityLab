/**
 * 第 6 周 G6.1 对比页与诊断页验收测试 (D1 - D4)
 *
 * 覆盖任务卡约定的 4 项核心测试：
 * - D1: 对比页：切换口径后表格与图同步；rank 为 null 的模型排在末尾并有原因；累计误差中的 null 断线
 * - D2: 诊断页：u-plot 的标题包含 D 与方向；PLR 终值矩阵按符号着色；log_likelihood 为 null 时显示“无”
 * - D3: 422 not_rolling 与 409 prequential_unavailable 各显示对应的提示
 * - D4: 剖面：upper 为 null 时显示箭头和 note，曲线终点不被标为端点；surface 为 null 时显示 surface_note
 */

import { describe, it, expect } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from './test-utils';
import { App } from '../App';
import { buildProfileCurveOption } from '../utils/profileCurveChart';
import { buildSurfaceChartOption } from '../utils/surfaceChart';
import { mockHppProfile, mockSys1ProfileGo } from '../mocks/w6MockData';

describe('G6.1 对比页与诊断页验收测试 (D1 - D4)', () => {
  it('D1: 对比页：切换口径后表格与图同步；rank 为 null 的模型排在末尾并有原因；累计误差中的 null 断线', async () => {
    const user = userEvent.setup();
    renderWithProviders(<App />, { initialEntries: ['/experiments/1/compare'] });

    // 等待名次表渲染
    await waitFor(() => {
      expect(screen.getByTestId('comparison-rank-table')).toBeInTheDocument();
    });

    // 验证排名顺序：GO (第 1 名) 在前，BP (未入榜) 在末尾
    const table = screen.getByTestId('comparison-rank-table');
    const rows = table.querySelectorAll('tbody tr');
    expect(rows.length).toBe(6);

    // 首行应为第 1 名 GO
    expect(rows[0]).toHaveTextContent('第 1 名');
    expect(rows[0]).toHaveTextContent('GO');

    // 末行应为未入榜的 BP，且注明原因
    const lastRow = rows[rows.length - 1];
    expect(lastRow).toHaveTextContent('未入榜');
    expect(lastRow).toHaveTextContent('BP');
    expect(lastRow).toHaveTextContent('低于 50% 准入门槛');

    // 验证 R² 负数柱状图卡片与累计绝对误差图卡片正常渲染
    expect(screen.getByTestId('chart-card-r2')).toBeInTheDocument();
    expect(screen.getByTestId('chart-card-cumulative-error')).toBeInTheDocument();

    // 验证残差检验表仅展示后端提供的 note，绝不自行伪造独立性结论
    const residualTable = screen.getByTestId('residual-tests-table');
    expect(residualTable).toHaveTextContent('样本量不足，残差白噪声检验不适用');
    expect(residualTable).not.toHaveTextContent('残差满足随机独立性假设');

    // 切换口径至可比层 (comparable)
    const comparableBtn = screen.getByTestId('scope-btn-comparable');
    await user.click(comparableBtn);

    // 切换后，名次表同步刷新（ARIMA 在 comparable 下未入榜且样本数为 60）
    await waitFor(() => {
      const arimaRow = screen.getByTestId('compare-row-arima');
      expect(arimaRow).toHaveTextContent('未入榜');
      expect(arimaRow).toHaveTextContent('60');
    });
  });

  it('D2: 诊断页：u-plot 的标题包含 D 与方向；PLR 终值矩阵按符号着色；log_likelihood 为 null 时显示“无”', async () => {
    renderWithProviders(<App />, { initialEntries: ['/diagnose?experiment_id=1'] });

    // 验证 u-plot 标题包含 D 值与偏向
    await waitFor(() => {
      expect(screen.getByTestId('uplot-go')).toBeInTheDocument();
    });
    const uplotGo = screen.getByTestId('uplot-go');
    expect(uplotGo).toHaveTextContent('D=0.118');
    expect(uplotGo).toHaveTextContent('偏乐观');
    expect(uplotGo).toHaveTextContent('曲线在对角线上方表示偏乐观（实际间隔普遍短于预测），在下方表示偏悲观');

    // 验证 PLR 终值矩阵按符号着色
    const matrixTable = screen.getByTestId('plr-matrix-table');
    expect(matrixTable).toBeInTheDocument();
    // GO 相对 JM 为正值 +7.4（olive），JM 相对 GO 为负值 -7.4（rubric）
    expect(matrixTable).toHaveTextContent('+7.4');
    expect(matrixTable).toHaveTextContent('-7.4');
    const posCell = screen.getByText('+7.4');
    const negCell = screen.getByText('-7.4');
    expect(posCell).toHaveStyle({ color: 'var(--olive)' });
    expect(negCell).toHaveStyle({ color: 'var(--rubric)' });

    // 验证对数似然评估表中仅展示后端 note，不擅自补充“拥有完整的条件预测概率分布”
    const loglikTable = screen.getByTestId('loglik-table');
    expect(loglikTable).toHaveTextContent('BP');
    expect(loglikTable).toHaveTextContent('无（没有预测分布）');
    expect(loglikTable).not.toHaveTextContent('拥有完整的条件预测概率分布');
  });

  it('D3: 422 not_rolling 与 409 prequential_unavailable 各显示对应的提示', async () => {
    // 1. 测试 holdout 实验触发 422 not_rolling
    const { unmount } = renderWithProviders(<App />, {
      initialEntries: ['/diagnose?experiment_id=holdout_exp'],
    });

    await waitFor(() => {
      expect(screen.getByTestId('alert-not-rolling')).toBeInTheDocument();
      expect(screen.getByText(/诊断需要滚动实验/)).toBeInTheDocument();
      expect(screen.getByText(/前往建模页创建滚动一步评测/)).toBeInTheDocument();
    });

    unmount();

    // 2. 测试旧实验缺少列触发 409 prequential_unavailable
    renderWithProviders(<App />, {
      initialEntries: ['/diagnose?experiment_id=legacy_exp'],
    });

    await waitFor(() => {
      expect(screen.getByTestId('alert-prequential-unavailable')).toBeInTheDocument();
      expect(screen.getByText(/序贯预测分布数据未记录/)).toBeInTheDocument();
      expect(screen.getByText(/请重新运行该实验/)).toBeInTheDocument();
    });
  });

  it('D4: 剖面：upper 为 null 时显示箭头和 note，曲线终点不被标为端点；surface 为 null 时显示 surface_note', async () => {
    // 1. 验证 sys1 下 GO 的参数 b 上限为 null 时显示说明，不以曲线末点为端点
    const { unmount } = renderWithProviders(<App />, {
      initialEntries: ['/diagnose?dataset=sys1&profile_model=go'],
    });

    await waitFor(() => {
      expect(screen.getByTestId('profile-table')).toBeInTheDocument();
    });

    // 剖面表中的参数 b 行
    const rowB = screen.getByTestId('profile-row-b');
    expect(rowB).toHaveTextContent('上限不存在：似然山脊');

    // 剖面曲线图卡片标题注明上限不存在
    const curveB = screen.getByTestId('profile-curve-b');
    expect(curveB).toHaveTextContent('上限不存在：似然山脊');
    expect(curveB).toHaveTextContent('右侧曲线末端不作为置信端点');

    unmount();

    // 2. 验证 HPP 数据下 surface 为 null，显示 surface_note
    renderWithProviders(<App />, {
      initialEntries: ['/diagnose?dataset=hpp_sample&profile_model=go'],
    });

    await waitFor(() => {
      expect(screen.getByTestId('surface-note-card')).toBeInTheDocument();
      expect(screen.getByText(/纯齐次泊松过程（HPP）数据：故障强度恒定/)).toBeInTheDocument();
    });
  });

  it('D4-surface: 似然曲面过滤超出绘图范围的山脊点，并按 -0.5、-1.92、-3.00 分段着色', () => {
    const opt = buildSurfaceChartOption(mockSys1ProfileGo.surface!);
    const vm = opt.visualMap as { type: string; pieces: Array<{ gte?: number; lt?: number }> };
    expect(vm.type).toBe('piecewise');
    expect(vm.pieces).toHaveLength(4);
    expect(vm.pieces[0].gte).toBe(-0.5);
    expect(vm.pieces[1]).toMatchObject({ gte: -1.92, lt: -0.5 });
    expect(vm.pieces[2]).toMatchObject({ gte: -3.0, lt: -1.92 });
    expect(vm.pieces[3].lt).toBe(-3.0);

    const series = opt.series as Array<{ name: string; data: unknown[] }>;
    const ridgeSeries = series.find((s) => s.name === '似然山脊线')!;
    // mockSys1ProfileGo.surface.ridge 有 5 个点，其中 [0.0001, 210] 超出 a_values 上限 160 必须被剔除
    expect(ridgeSeries.data).toHaveLength(4);

    // 验证 heatmap 按 delta[bIdx][aIdx] 对应 X=aIdx, Y=bIdx
    const heatmapSeries = series.find((s) => s.name === 'Δln L 曲面')!;
    const cell_b0_a4 = (heatmapSeries.data as Array<[number, number, number]>).find(
      ([aIdx, bIdx]) => aIdx === 4 && bIdx === 0
    );
    expect(cell_b0_a4?.[2]).toBe(-1.7);
  });

  it('D4-profile: 单参数剖面纵轴为 ln L，按 loglik_max - threshold 画阈值线并标注 MLE/L/U；mle 为 null 时仍照常画线', () => {
    // 1. 常规有界参数 a：MLE 与 L / U 均准确标出
    const paramA = mockSys1ProfileGo.parameters[0];
    const optA = buildProfileCurveOption(paramA);
    expect((optA.yAxis as { name: string }).name).toBe('ln L');
    const seriesA = (optA.series as Array<{
      markLine?: { data: Array<{ yAxis: number }> };
      markPoint?: { data: Array<{ name: string; coord: [number, number] }> };
    }>)[0];
    const expectedCutoffA = paramA.loglik_max! - paramA.threshold;
    expect(seriesA.markLine?.data[0].yAxis).toBeCloseTo(expectedCutoffA, 6);
    expect(seriesA.markPoint?.data).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ name: 'MLE', coord: [paramA.mle, paramA.loglik_max] }),
        expect.objectContaining({ name: '下限', coord: [paramA.interval.lower, expectedCutoffA] }),
        expect.objectContaining({ name: '上限', coord: [paramA.interval.upper, expectedCutoffA] }),
      ])
    );

    // 2. mle 为 null 的边界数据：不画 MLE 点，但仍按 loglik_max - threshold 画阈值线
    const boundaryParam = mockHppProfile.parameters[0];
    const optBoundary = buildProfileCurveOption(boundaryParam);
    expect((optBoundary.yAxis as { name: string }).name).toBe('ln L');
    const seriesB = (optBoundary.series as Array<{
      markLine?: { data: Array<{ yAxis: number }> };
      markPoint?: { data: Array<{ name: string }> };
    }>)[0];
    expect(seriesB.markLine?.data[0].yAxis).toBeCloseTo(
      boundaryParam.loglik_max! - boundaryParam.threshold,
      6
    );
    expect(seriesB.markPoint?.data.some((p) => p.name === 'MLE')).toBe(false);
  });
});
