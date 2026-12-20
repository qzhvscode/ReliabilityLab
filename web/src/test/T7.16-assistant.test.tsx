import { fireEvent, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import { AssistantPanel } from '../pages/experiments/AssistantPanel';
import type { AssistantResponse } from '../types/api';
import { renderWithProviders } from './test-utils';

afterEach(() => vi.restoreAllMocks());

const reply = (answer: string, extra: Partial<AssistantResponse> = {}): AssistantResponse => ({
  answer,
  model: 'test', usage: { total_tokens: 42 }, elapsed_s: 0.2,
  sent_context: '{"runs":[]}', context_truncated: false,
  checked: { n_unmatched: 0, n_weak: 0, n_matched: 0, limitation: '数值核对说明', matches: [] },
  ...extra,
});
const configured = () =>
  vi.spyOn(api, 'getAssistantStatus').mockResolvedValue({ configured: true, model: 'test' });

it('disables the panel without issuing an explanation request when unconfigured', async () => {
  vi.spyOn(api, 'getAssistantStatus').mockResolvedValue({ configured: false, model: 'test' });
  const ask = vi.spyOn(api, 'askExperimentAssistant');
  renderWithProviders(<AssistantPanel experimentId={13} />);
  expect(await screen.findByText('未配置 DeepSeek 密钥，此功能关闭。')).toBeVisible();
  expect(screen.queryByRole('button', { name: '发送给 DeepSeek' })).not.toBeInTheDocument();
  expect(ask).not.toHaveBeenCalled();
});

it('highlights unmatched digits and distinguishes weak matches after an explicit send', async () => {
  configured();
  const ask = vi.spyOn(api, 'askExperimentAssistant').mockResolvedValue(reply('📊 34 和 **987654**', {
    checked: {
      n_unmatched: 1, n_weak: 1, n_matched: 1, limitation: '数值核对说明',
      matches: [
        { text: '34', start: 2, end: 4, significant_digits: 2, source: '$.a', weak: true },
        { text: '987654', start: 9, end: 15, significant_digits: 6, source: null, weak: false },
      ],
    },
  }));
  renderWithProviders(<AssistantPanel experimentId={13} />);
  const user = userEvent.setup();
  await user.type(await screen.findByRole('textbox'), '怎么解释？');
  expect(ask).not.toHaveBeenCalled();
  await user.click(screen.getByRole('button', { name: '发送给 DeepSeek' }));
  expect((await screen.findByTestId('assistant-unmatched')).textContent).toBe('987654');
  expect(screen.getByTestId('assistant-weak').textContent).toBe('34');
  expect(screen.getByText(/有 1 个数字在计算结果中找不到/)).toBeVisible();
  expect(ask).toHaveBeenCalledWith(13, '怎么解释？');
  await user.click(screen.getByText('本次发送给 DeepSeek 的内容'));
  expect(screen.getByText('{"runs":[]}')).toBeVisible();
});

it('sends earlier turns with a follow-up and grants raw observations once', async () => {
  configured();
  const ask = vi.spyOn(api, 'askExperimentAssistant')
    .mockResolvedValueOnce(reply('第一答'))
    .mockResolvedValueOnce(reply('第二答'));
  renderWithProviders(<AssistantPanel experimentId={13} />);
  const user = userEvent.setup();
  await user.type(await screen.findByRole('textbox'), '第一问{Enter}');
  await screen.findByText('第一答');
  expect(screen.getByRole('textbox')).toHaveValue('');

  const consent = screen.getByRole('checkbox', { name: /本次允许/ });
  expect(consent).not.toBeChecked();
  await user.click(consent);
  await user.type(screen.getByRole('textbox'), '追问{Enter}');
  await screen.findByText('第二答');
  expect(ask).toHaveBeenLastCalledWith(13, '追问', {
    include_observations: true,
    history: [{ role: 'user', content: '第一问' }, { role: 'assistant', content: '第一答' }],
  });
  expect(consent).not.toBeChecked();
  expect(within(screen.getByRole('log')).getByText('第一问')).toBeVisible();

  await user.click(screen.getByRole('button', { name: /新对话/ }));
  expect(screen.queryByText('第一答')).not.toBeInTheDocument();
});

it('keeps the question when a request fails and retries without the failed turn', async () => {
  configured();
  const ask = vi.spyOn(api, 'askExperimentAssistant')
    .mockRejectedValueOnce(new Error('DeepSeek 请求超时'))
    .mockResolvedValueOnce(reply('重试后的回答'));
  renderWithProviders(<AssistantPanel experimentId={13} />);
  const user = userEvent.setup();
  await user.type(await screen.findByRole('textbox'), '问题{Enter}');
  expect(await screen.findByRole('alert')).toHaveTextContent('DeepSeek 请求超时');
  await user.click(screen.getByRole('button', { name: '重试' }));
  expect(await screen.findByText('重试后的回答')).toBeVisible();
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  expect(screen.getAllByText('问题')).toHaveLength(1);
  expect(ask).toHaveBeenLastCalledWith(13, '问题');
});

it('does not send on the Enter that confirms an input-method candidate', async () => {
  configured();
  const ask = vi.spyOn(api, 'askExperimentAssistant').mockResolvedValue(reply('答'));
  renderWithProviders(<AssistantPanel experimentId={13} />);
  const box = await screen.findByRole('textbox');
  fireEvent.change(box, { target: { value: '拼音' } });
  fireEvent.keyDown(box, { key: 'Enter', isComposing: true });
  expect(ask).not.toHaveBeenCalled();
});

it('renders headings, lists and bold text as elements and never as HTML', async () => {
  configured();
  vi.spyOn(api, 'askExperimentAssistant').mockResolvedValue(
    reply('## 结论\n\n1. **MO** 最好\n\n2. GO 次之\n\n<img src=x>', {
      checked: {
        n_unmatched: 1, n_weak: 0, n_matched: 1, limitation: '数值核对说明',
        // 列表序号“1.”不是数值，不应计入
        matches: [{ text: '1', start: 7, end: 8, significant_digits: 1, source: null, weak: false }],
      },
    })
  );
  renderWithProviders(<AssistantPanel experimentId={13} />);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: /哪个模型预测得最好/ }));
  expect(await screen.findByRole('heading', { name: '结论' })).toBeVisible();
  expect(screen.getAllByRole('listitem')).toHaveLength(2);
  expect(screen.getByText('MO').tagName).toBe('STRONG');
  expect(screen.getByText('<img src=x>')).toBeVisible();
  expect(screen.getByText(/都能在计算结果中找到/)).toBeVisible();
});
