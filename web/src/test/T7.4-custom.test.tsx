import { describe, expect, it } from 'vitest';
import { fireEvent, screen } from '@testing-library/react';
import { App } from '../App';
import { renderWithProviders } from './test-utils';

const save = () => screen.getByRole('button', { name: '保存并启用' });

describe('T7.4 自定义公式', () => {
  it('通过准入测试前不能保存；修改公式后要重新测试', async () => {
    renderWithProviders(<App />, { initialEntries: ['/custom'] });
    expect(save()).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: '准入测试' }));
    expect(await screen.findByTestId('admission-table')).toHaveTextContent('通过');
    expect(save()).toBeEnabled();
    fireEvent.change(screen.getByLabelText('均值函数'), { target: { value: 'a*t' } });
    expect(save()).toBeDisabled();
    expect(screen.queryByTestId('admission-table')).toBeNull();
  });

  it('未通过时显示原因且不能保存', async () => {
    renderWithProviders(<App />, { initialEntries: ['/custom'] });
    fireEvent.change(screen.getByLabelText('均值函数'), { target: { value: 'bad*t' } });
    fireEvent.click(screen.getByRole('button', { name: '准入测试' }));
    expect(await screen.findByText('模拟：出现下降')).toBeInTheDocument();
    expect(save()).toBeDisabled();
  });

  it('保存成功后给出去建模页的入口', async () => {
    renderWithProviders(<App />, { initialEntries: ['/custom'] });
    fireEvent.click(screen.getByRole('button', { name: '准入测试' }));
    await screen.findByTestId('admission-table');
    fireEvent.click(save());
    expect(await screen.findByText(/已保存 delayed_s/)).toBeInTheDocument();
  });
});
