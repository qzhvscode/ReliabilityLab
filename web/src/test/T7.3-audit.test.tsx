import { describe, expect, it } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { App } from '../App';
import { SensitivityChart } from '../components/common/SensitivityChart';
import { renderWithProviders } from './test-utils';

describe('T7.3 审计与敏感性', () => {
  it('审计页：缺失的 MAE 显示“无”，覆盖与最优单模型来自接口', async () => {
    renderWithProviders(<App />, { initialEntries: ['/audit?dataset=ntds'] });
    fireEvent.click(screen.getByRole('button', { name: '运行审计' }));
    const table = await screen.findByTestId('audit-table');
    expect(table).toHaveTextContent('11.1');
    expect(table).toHaveTextContent('无');
    expect(screen.getByText('3/5')).toBeInTheDocument();
    expect(screen.getByText(/GM11/)).toBeInTheDocument();
  });

  it('审计页：窗口非法时不能提交；后端错误原样显示', async () => {
    renderWithProviders(<App />, { initialEntries: ['/audit?dataset=bad'] });
    fireEvent.change(screen.getByLabelText('训练段'), { target: { value: '0' } });
    expect(screen.getByRole('button', { name: '运行审计' })).toBeDisabled();
    fireEvent.change(screen.getByLabelText('训练段'), { target: { value: '26' } });
    fireEvent.click(screen.getByRole('button', { name: '运行审计' }));
    await waitFor(() => expect(screen.getByText('窗口不合法')).toBeInTheDocument());
  });

  it('敏感性曲线展开后才请求，并说明达不到的个数', async () => {
    renderWithProviders(<SensitivityChart dataset="sys1" model="GO" mission={1} />);
    expect(screen.queryByTestId('sensitivity-go')).toBeNull();
    fireEvent.click(screen.getByRole('button'));
    expect(await screen.findByTestId('sensitivity-go')).toHaveTextContent('达不到的目标共 1 个');
  });
});
