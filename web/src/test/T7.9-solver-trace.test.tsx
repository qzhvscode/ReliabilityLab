import { afterEach, expect, it, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { api } from '../api/client';
import { GM11Walkthrough, SolverWalkthrough } from '../pages/diagnose/SolverWalkthrough';
import { buildSurfaceChartOption } from '../utils/surfaceChart';
import { mockSys1ProfileGo } from '../mocks/w6MockData';
import { renderWithProviders } from './test-utils';

afterEach(() => vi.restoreAllMocks());

it('plays accepted steps and keeps a failed candidate separate from a final estimate', async () => {
  vi.spyOn(api, 'getSolverTrace').mockResolvedValue({
    dataset: 'ntds', model: 'iss', status: 'not_identifiable', warnings: ['无法辨识'],
    param_names: ['a', 'b', 'beta'], n_obs: 26, params: null, selected_start: 0,
    sampling: 'none', attempts: [{
      stage: 'profile', selected: true, n_iter: 1, message: '边界',
      points: [{ x: [20, 0.03, 4], fun: 90 }, { x: [21, 0.04, 5], fun: 80 }],
    }],
  });
  const user = userEvent.setup();
  renderWithProviders(<SolverWalkthrough dataset="ntds" model="iss" />);
  await user.click(screen.getByRole('button', { name: '查看求解轨迹' }));
  expect(await screen.findByTestId('solver-step')).toHaveTextContent('起点');
  await user.click(screen.getByRole('button', { name: '下一步' }));
  expect(screen.getByTestId('solver-step')).toHaveTextContent('迭代');
  expect(screen.getByText('无法辨识', { exact: false })).toBeVisible();
  expect(screen.queryByTestId('solver-final')).not.toBeInTheDocument();
});

it('expands the GM training-window steps on request', async () => {
  const call = vi.spyOn(api, 'getGM11Steps').mockResolvedValue({
    dataset: 'ntds', unit: 'days', m: 7, n_train: 26, original: [1], accumulated: [1, 2],
    adjacent_means: [1.5], matrix_b: [[-1.5, 1]], vector_y: [1], a: -0.1, b: 2,
    alpha: 0.08, grade: 3, response_formula: 'X(k+1)', response: [1, 2],
    restored: [1, 3], next_interval: 2,
  });
  const user = userEvent.setup();
  renderWithProviders(<GM11Walkthrough dataset="ntds" />);
  const section = within(screen.getByTestId('gm11-walkthrough'));
  await user.click(section.getByRole('button', { name: '开始分步演示' }));
  expect(await section.findByText('1. 窗口内的原始失效时刻')).toBeVisible();
  await user.click(section.getByRole('button', { name: '展开下一步' }));
  expect(section.getByText('2. 一次累加')).toBeVisible();
  expect(call).toHaveBeenCalledWith('ntds', 26);
});

it('overlays actual coordinates without drawing an MLE marker during playback', () => {
  const surface = mockSys1ProfileGo.surface!;
  const first: [number, number] = [surface.a_values[0], surface.b_values[0]];
  const series = buildSurfaceChartOption(surface, [first], true).series;
  expect(series).toEqual(expect.arrayContaining([
    expect.objectContaining({ name: '求解轨迹', data: [first] }),
  ]));
  expect(series).not.toEqual(expect.arrayContaining([
    expect.objectContaining({ name: 'MLE 估计点' }),
  ]));
});
