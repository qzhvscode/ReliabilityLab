import { describe, it, expect } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { server } from '../mocks/server';
import { renderWithProviders } from './test-utils';
import { App } from '../App';

const job = {
  id: 'job1', dataset: 'sys1', mode: 'rolling', models: ['go'], status: 'running', done: 30, total: 120, model: 'GO',
  created_at: '2026-11-25T00:00:00Z', started_at: null, finished_at: null, experiment_id: null, error: null,
  cancel_requested: false,
};

describe('T7.5 后台实验与上传向导', () => {
  it('提交后显示进度，完成后进入实验详情', async () => {
    const user = userEvent.setup();
    let polls = 0;
    server.use(
      http.get('/experiment-jobs/:id', () => {
        polls += 1;
        return HttpResponse.json(polls < 2 ? job : { ...job, status: 'done', done: 120, experiment_id: 1 });
      })
    );
    renderWithProviders(<App />, { initialEntries: ['/modeling?dataset=sys1'] });
    await user.click(await screen.findByRole('button', { name: /开始运行实验/ }));
    expect(await screen.findByText(/已完成 30 \/ 120 个预测步/)).toBeInTheDocument();
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '25');
    expect(await screen.findByText('实验 #1 · sys1 (holdout)', {}, { timeout: 5000 })).toBeInTheDocument();
  });

  it('可以取消；取消与失败都如实显示', async () => {
    const user = userEvent.setup();
    renderWithProviders(<App />, { initialEntries: ['/modeling?dataset=sys1&job=job1'] });
    await user.click(await screen.findByRole('button', { name: '取消实验' }));
    expect(await screen.findByRole('button', { name: '正在停止...' })).toBeDisabled();
    server.use(
      http.get('/experiment-jobs/:id', () => HttpResponse.json({ ...job, status: 'failed', error: 'RuntimeError: boom' }))
    );
    expect(await screen.findByText('RuntimeError: boom', {}, { timeout: 5000 })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: '关闭' }));
    await waitFor(() => expect(screen.queryByTestId('job-progress')).not.toBeInTheDocument());
    expect(screen.getByRole('button', { name: /开始运行实验/ })).not.toBeDisabled();
  });

  it('服务重启后任务丢失：显示原因，不会一直转圈', async () => {
    server.use(
      http.get('/experiment-jobs/:id', () =>
        HttpResponse.json({ error: { code: 'unknown_job', message: '没有这个任务，可能服务已重启', field: null, detail: null } }, { status: 404 })
      )
    );
    renderWithProviders(<App />, { initialEntries: ['/modeling?dataset=sys1&job=gone'] });
    expect(await screen.findByText(/可能服务已重启/)).toBeInTheDocument();
  });

  it('上传向导：预览、建议口径与不能导入的原因', async () => {
    const user = userEvent.setup();
    renderWithProviders(<App />, { initialEntries: ['/datasets'] });
    await user.click(await screen.findByText('＋ 导入外部数据'));
    await user.upload(screen.getByLabelText(/选择数据文件/), new File(['gap\n5\n2\n9'], 'x.csv', { type: 'text/csv' }));
    const box = await screen.findByTestId('upload-preview');
    expect(box).toHaveTextContent('共 3 行数据');
    expect(box).toHaveTextContent('建议口径：失效间隔（把握低）');
    expect(screen.queryByLabelText(/观测截止时间/)).not.toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText(/数据口径/), 'failure_times');
    expect(box).toHaveTextContent('按“累计失效时刻”不能导入：模拟：时刻下降');
    expect(screen.getByLabelText(/观测截止时间/)).toBeInTheDocument();
  });

  it('多列文件必须先选列', async () => {
    const user = userEvent.setup();
    server.use(
      http.post('/datasets/preview', () =>
        HttpResponse.json({
          n_rows: 2, has_header: true, columns: ['i', 'gap'], column: null, sample: [['1', '5'], ['2', '3']],
          suggested_kind: null, confidence: null, reason: null, kinds: [],
        })
      )
    );
    renderWithProviders(<App />, { initialEntries: ['/datasets'] });
    await user.click(await screen.findByText('＋ 导入外部数据'));
    await user.upload(screen.getByLabelText(/选择数据文件/), new File(['i,gap\n1,5\n2,3'], 'two.csv', { type: 'text/csv' }));
    expect(await screen.findByLabelText('要使用的列')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: '确认导入' }));
    expect(screen.getByText('文件有多列，请选择要使用的列')).toBeInTheDocument();
  });

  it('实验记录页列出后台实验；详情页有数据体检', async () => {
    server.use(http.get('/experiment-jobs', () => HttpResponse.json([job])));
    const view = renderWithProviders(<App />, { initialEntries: ['/experiments'] });
    expect(await screen.findByTestId('active-jobs')).toHaveTextContent('运行中 30 / 120');
    view.unmount();
    renderWithProviders(<App />, { initialEntries: ['/datasets/sys1'] });
    expect(await screen.findByText(/数据体检（只检查，不修改数据）/)).toBeInTheDocument();
  });
});
