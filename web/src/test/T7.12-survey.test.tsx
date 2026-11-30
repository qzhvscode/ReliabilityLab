import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import { SurveyPage } from '../pages/survey/SurveyPage';
import { renderWithProviders } from './test-utils';

afterEach(() => vi.restoreAllMocks());

it('shows the saved run settings, rows, and status counts', async () => {
  const timestamp = '2026-11-28T00:00:00Z';
  const getSurvey = vi.spyOn(api, 'getSurvey').mockResolvedValue({
    generated_at_utc: timestamp,
    models: ['GO', 'JM'],
    start_rule: 'min(max(ceil(n/2), 20), n-1)',
    refit_every: 20,
    omitted: [{ model: 'BP', reason: '避免重复拟合' }],
    note: '数据集数量有限，不能推断因果。',
    rows: [{
      dataset: 'ntds', n: 31, unit: 'tests', trend: 'HPP', primary: [],
      start: 20, comparable_n: 11, best_model: 'GO', best_mae: 2.5,
      fit_statuses: { GO: { OK: 1 } },
      prediction_statuses: { GO: { OK: 11 } },
      excluded_coverage: { JM: 0.2 },
      warning: '',
    }],
  });

  renderWithProviders(<SurveyPage />);
  expect(await screen.findByText(timestamp)).toHaveAttribute('datetime', timestamp);
  expect(screen.getByRole('rowheader', { name: 'ntds' })).toBeVisible();
  expect(screen.getByText('BP：避免重复拟合')).toBeVisible();
  await userEvent.click(screen.getByText('查看统计'));
  expect(screen.getByText('GO · OK 11')).toBeVisible();
  expect(screen.getByText('JM · 20%')).toBeVisible();
  expect(getSurvey).toHaveBeenCalledTimes(1);
});
