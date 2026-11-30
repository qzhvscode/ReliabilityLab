import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import { AssistantPanel } from '../pages/experiments/AssistantPanel';
import { renderWithProviders } from './test-utils';

afterEach(() => vi.restoreAllMocks());

it('disables the panel without issuing an explanation request when unconfigured', async () => {
  vi.spyOn(api, 'getAssistantStatus').mockResolvedValue({ configured: false, model: 'test' });
  const ask = vi.spyOn(api, 'askExperimentAssistant');
  renderWithProviders(<AssistantPanel experimentId={13} />);
  expect(await screen.findByText('未配置 DeepSeek 密钥，此功能关闭。')).toBeVisible();
  expect(screen.queryByRole('button', { name: '发送给 DeepSeek' })).not.toBeInTheDocument();
  expect(ask).not.toHaveBeenCalled();
});

it('highlights unmatched digits and distinguishes weak matches after an explicit send', async () => {
  vi.spyOn(api, 'getAssistantStatus').mockResolvedValue({ configured: true, model: 'test' });
  const ask = vi.spyOn(api, 'askExperimentAssistant').mockResolvedValue({
    answer: '📊 34 和 987654',
    model: 'test', usage: { total_tokens: 42 }, elapsed_s: 0.2,
    sent_context: '{"runs":[]}', context_truncated: false,
    checked: {
      n_unmatched: 1, n_weak: 1, n_matched: 1, limitation: '数值核对说明',
      matches: [
        { text: '34', start: 2, end: 4, significant_digits: 2, source: '$.a', weak: true },
        { text: '987654', start: 7, end: 13, significant_digits: 6, source: null, weak: false },
      ],
    },
  });
  renderWithProviders(<AssistantPanel experimentId={13} />);
  const user = userEvent.setup();
  await user.type(await screen.findByRole('textbox'), '怎么解释？');
  expect(ask).not.toHaveBeenCalled();
  await user.click(screen.getByRole('button', { name: '发送给 DeepSeek' }));
  expect(await screen.findByTestId('assistant-unmatched')).toHaveTextContent('987654');
  expect(screen.getByTestId('assistant-weak')).toHaveTextContent('34（未证实）');
  expect(ask).toHaveBeenCalledWith(13, '怎么解释？');
  await user.click(screen.getByText('本次发送给 DeepSeek 的内容'));
  expect(screen.getByText('{"runs":[]}')).toBeVisible();
  const consent = screen.getByRole('checkbox', { name: /本次允许/ });
  expect(consent).not.toBeChecked();
  await user.click(consent);
  await user.click(screen.getByRole('button', { name: '发送给 DeepSeek' }));
  expect(ask).toHaveBeenLastCalledWith(13, '怎么解释？', { include_observations: true });
  expect(consent).not.toBeChecked();
});