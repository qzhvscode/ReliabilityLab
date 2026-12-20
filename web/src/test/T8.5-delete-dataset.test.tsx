import { describe, it, expect, vi, afterEach } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { App } from '../App';
import { server } from '../mocks/server';
import { mockDatasetsList } from '../mocks/data';
import { renderWithProviders } from './test-utils';

const uploaded = { ...mockDatasetsList[0], name: 'my_data', source: 'upload' };

const setup = (inUse: boolean) => {
  let rows = [...mockDatasetsList, uploaded];
  const calls: string[] = [];
  server.use(
    http.get('/datasets', () => HttpResponse.json(rows)),
    http.delete('/datasets/:name', ({ request, params }) => {
      const url = new URL(request.url);
      calls.push(url.search);
      if (inUse && url.searchParams.get('with_experiments') !== 'true') {
        return HttpResponse.json(
          { error: { code: 'dataset_in_use', message: '数据集 my_data 已被 2 个实验使用', field: 'name' } },
          { status: 409 }
        );
      }
      rows = rows.filter((row) => row.name !== params.name);
      return new HttpResponse(null, { status: 204 });
    })
  );
  renderWithProviders(<App />, { initialEntries: ['/datasets'] });
  return calls;
};

describe('删除上传的数据集', () => {
  afterEach(() => vi.restoreAllMocks());

  it('只有上传的数据集有删除按钮；确认后从列表消失', async () => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
    const calls = setup(false);
    const button = await screen.findByRole('button', { name: '删除 my_data' });
    expect(screen.getAllByRole('button', { name: /^删除 / })).toHaveLength(1);

    fireEvent.click(button);
    expect(calls).toEqual([]);

    confirm.mockReturnValue(true);
    fireEvent.click(button);
    await waitFor(() => expect(screen.queryByText('my_data')).not.toBeInTheDocument());
    expect(calls).toEqual(['']);
  });

  it('已有实验使用时再次确认，取消则保留', async () => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(true).mockReturnValueOnce(false);
    const calls = setup(true);
    fireEvent.click(await screen.findByRole('button', { name: '删除 my_data' }));
    await waitFor(() => expect(confirm).toHaveBeenCalledTimes(2));
    expect(confirm.mock.calls[1][0]).toContain('2 个实验');
    expect(screen.getByText('my_data')).toBeInTheDocument();

    confirm.mockReturnValue(true);
    await waitFor(() => expect(screen.getByRole('button', { name: '删除 my_data' })).toBeEnabled());
    fireEvent.click(screen.getByRole('button', { name: '删除 my_data' }));
    await waitFor(() => expect(screen.queryByText('my_data')).not.toBeInTheDocument());
    expect(calls).toEqual(['', '', '?with_experiments=true']);
  });
});
