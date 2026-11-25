import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { FindingsPanel } from '../components/common/Findings';
import { App } from '../App';
import { mockFindings } from '../mocks/insightsMockData';
import { renderWithProviders } from './test-utils';

describe('T7.2 规则解读', () => {
  it('三种写法切换只换显示，结论原样保留', () => {
    render(<FindingsPanel findings={mockFindings} />);
    expect(screen.getByText('模拟结论：趋势')).toBeInTheDocument();
    expect(screen.queryByText('模拟依据：统计量')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: '方法与依据' }));
    expect(screen.getByText('模拟依据：统计量')).toBeInTheDocument();
    expect(screen.getByText('模拟结论：趋势')).toBeInTheDocument();
  });

  it('可以只看需注意的；没有内容时显示“无”', () => {
    const { rerender } = render(<FindingsPanel findings={mockFindings} />);
    fireEvent.click(screen.getByRole('checkbox'));
    expect(screen.queryByText('模拟结论：趋势')).toBeNull();
    expect(screen.getByText('模拟结论：残差')).toBeInTheDocument();
    rerender(<FindingsPanel findings={[]} />);
    expect(screen.getByText('无')).toBeInTheDocument();
  });

  it('开篇三问页依次给出三问，并校验目标可靠度', async () => {
    renderWithProviders(<App />, { initialEntries: ['/questions?dataset=sys1'] });
    await waitFor(() => expect(screen.getAllByTestId('finding-trend').length).toBe(1));
    expect(screen.getByText(/可靠性在增长吗/)).toBeInTheDocument();
    expect(screen.getByText(/能发布吗/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText(/不要只取最乐观的一个/)).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText('目标可靠度'), { target: { value: '1.5' } });
    expect(screen.getByText('目标可靠度须在 (0, 1) 内')).toBeInTheDocument();
  });
});
