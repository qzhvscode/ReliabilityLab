import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import { ModelAdvisor } from '../pages/custom/ModelAdvisor';
import { renderWithProviders } from './test-utils';
import type { components } from '../types/api.generated';

afterEach(() => vi.restoreAllMocks());

it('shows offline results, keeps rejected formulas disabled and highlights unchecked AI numbers', async () => {
  vi.spyOn(api, 'getDatasets').mockResolvedValue([{
    name: 'ntds', data_kind: 'interfailure_times', unit: 'days', n_failures: 34,
    censored: false, trend: 'GROWTH', recommended_families: [], source: 'builtin',
  }]);
  vi.spyOn(api, 'getAssistantStatus').mockResolvedValue({ configured: false, model: 'test' });
  const reply: components['schemas']['ModelAdviceJob'] = {
    id: 'advice', status: 'done', done: 2, total: 2, stage: null, error: null, cancel_requested: false,
    result: {
      assessment: { adequate: true, reasons: ['现有模型已拟合'], n_train: 26, n_validation: 6,
        evaluation_target: 'failure_interval', trend: 'GROWTH', recommendation: ['GO'], builtins: [] },
      ai: { status: 'disabled', reason: 'AI 未配置', sent_context: null, context_truncated: false,
        model: null, web_search_used: false, usage: {} },
      candidates: [
        { id: 'catalog', source: 'catalog', label: '模型库候选', expression: 'a*t', rank: 1,
          score: null, references: [], verification: [] },
        { id: 'rejected', source: 'ai', label: 'AI 拒绝项', expression: 'f(t)', rank: null,
          score: null, references: [], verification: [{ step: 'parse', status: 'rejected', reason: '语法不支持' }],
          rationale: '误差 987654',
          rationale_numbers: { n_matched: 0, n_unmatched: 1, n_weak: 0, limitation: '范围',
            matches: [{ text: '987654', start: 3, end: 9, significant_digits: 6, source: null, weak: false }] },
        },
      ],
    },
  };
  const start = vi.spyOn(api, 'startModelAdvice').mockResolvedValue(reply);
  vi.spyOn(api, 'getModelAdviceJob').mockResolvedValue(reply);
  renderWithProviders(<ModelAdvisor />);
  const user = userEvent.setup();
  await user.selectOptions(screen.getByLabelText('推荐数据集'), await screen.findByRole('option', { name: 'ntds' }));
  expect(await screen.findByText('AI 未启用，仍可使用离线模型库。')).toBeVisible();
  await user.click(screen.getByRole('button', { name: '开始模型推荐' }));
  expect(start).toHaveBeenCalledOnce();
  expect(await screen.findByRole('heading', { name: '候选模型' })).toBeVisible();
  const rejected = screen.getByRole('row', { name: /AI 拒绝项/ });
  expect(within(rejected).getByRole('button', { name: '选定并运行' })).toBeDisabled();
  await user.click(within(rejected).getByText('查看验证'));
  expect(within(rejected).getByText(/语法不支持/)).toBeVisible();
  expect(within(rejected).getByTitle('未匹配到训练摘要')).toHaveTextContent('987654');
});