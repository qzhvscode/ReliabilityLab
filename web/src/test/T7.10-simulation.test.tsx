import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import { SimulationPage } from '../pages/simulation/SimulationPage';
import type { SimulationJob } from '../types/api';
import { renderWithProviders } from './test-utils';

afterEach(() => vi.restoreAllMocks());

it('sends the selected model parameters and shows both denominators and failures', async () => {
  const ok = { covered: 1, total: 1, rate: 1, lower: 0.025, upper: 1 };
  const all = { covered: 1, total: 2, rate: 0.5, lower: 0.013, upper: 0.987 };
  const empty = { covered: 0, total: 0, rate: null, lower: null, upper: null };
  const job: SimulationJob = {
    id: 'simulation', status: 'done', done: 2, total: 2, cancel_requested: false,
    created_at: '2026-11-28T00:00:00Z', started_at: null, finished_at: null, error: null,
    result: {
      model: 'mo', params: { lambda0: 0.4, theta: 0.04 }, label: '模拟数据', method: 'inverse', expected_events: 10,
      horizon: 300, reps: 2, seed: '0', statuses: { OK: 1, FAILED: 1 },
      parameters: { theta: {
        truth: 0.04, bias: null, rmse: null, wald_ok: ok, wald_all: all,
        profile_ok: empty, profile_all: all, wald_unavailable_ok: 0, profile_unavailable_ok: 1,
      } },
      replications: [],
    },
  };
  const start = vi.spyOn(api, 'startSimulationJob').mockResolvedValue(job);
  vi.spyOn(api, 'getSimulationJob').mockResolvedValue(job);
  const user = userEvent.setup();
  renderWithProviders(<SimulationPage />);
  await user.selectOptions(screen.getByLabelText('模型'), 'mo');
  expect(screen.getByLabelText('真值 lambda0')).toHaveValue(0.4);
  await user.click(screen.getByRole('button', { name: '运行模拟' }));
  expect(await screen.findByRole('heading', { name: '模拟数据 · 覆盖率' })).toBeVisible();
  expect(start).toHaveBeenCalledWith(expect.objectContaining({
    model: 'mo', params: { lambda0: 0.4, theta: 0.04 },
  }), expect.anything());
  expect(screen.getByRole('columnheader', { name: 'Wald · 仅 OK' })).toBeVisible();
  expect(screen.getByRole('columnheader', { name: 'Wald · 全样本' })).toBeVisible();
  expect(screen.getByText(/1\/1 · 100\.0%/)).toBeVisible();
  expect(screen.getAllByText(/1\/2 · 50\.0%/)).toHaveLength(2);
  expect(screen.getByText(/FAILED 1/)).toBeVisible();
});