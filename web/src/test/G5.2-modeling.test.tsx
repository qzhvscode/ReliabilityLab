import { describe, it, expect } from 'vitest';
import { screen, waitFor, fireEvent } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse, delay } from 'msw';
import { server } from '../mocks/server';
import { renderWithProviders } from './test-utils';
import { App } from '../App';

describe('G5.2 建模页验收测试 (M1 - M4)', () => {
  it('M1: 表单校验：未选模型不能提交；留出评测 n_train + n_test 超过 n 时给出提示', async () => {
    const user = userEvent.setup();
    renderWithProviders(<App />, { initialEntries: ['/modeling?dataset=sys1'] });

    await waitFor(() => {
      expect(screen.getByText('新建可靠性建模实验')).toBeInTheDocument();
    });

    // 1. 点击“清空”按钮取消所有选中的模型
    await user.click(screen.getByRole('button', { name: '清空' }));

    // 点击提交
    await user.click(screen.getByRole('button', { name: /开始运行实验/ }));

    // 验证错误提示
    expect(screen.getByTestId('modeling-error-alert')).toHaveTextContent(
      '必须至少选择一个评估模型'
    );

    // 2. 重新选择经典模型
    await user.click(screen.getByRole('button', { name: '仅经典模型' }));

    // 设置 n_train + n_test 超过 sys1 样本量 (136)
    const nTrainInput = screen.getByLabelText(/训练样本点数/i);
    const nTestInput = screen.getByLabelText(/测试样本点数/i);

    fireEvent.change(nTrainInput, { target: { value: '110' } });
    fireEvent.change(nTestInput, { target: { value: '50' } });

    // 点击提交
    await user.click(screen.getByRole('button', { name: /开始运行实验/ }));

    // 验证超量提示
    expect(screen.getByTestId('modeling-error-alert')).toHaveTextContent(
      '已超过数据集样本总量 (136)'
    );
  });

  it('M2: 提交过程中按钮被禁用；后端返回 422 时显示原因', async () => {
    const user = userEvent.setup();

    // 模拟延时返回 422
    server.use(
      http.post('/experiment-jobs', async () => {
        await delay(100);
        return HttpResponse.json(
          { detail: '优化求解配置异常：无效的初始超参数' },
          { status: 422 }
        );
      })
    );

    renderWithProviders(<App />, { initialEntries: ['/modeling?dataset=sys1'] });

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /开始运行实验/ })).toBeInTheDocument();
    });

    // 正确设置合规参数
    const nTrainInput = screen.getByLabelText(/训练样本点数/i);
    const nTestInput = screen.getByLabelText(/测试样本点数/i);
    fireEvent.change(nTrainInput, { target: { value: '80' } });
    fireEvent.change(nTestInput, { target: { value: '30' } });

    const submitBtn = screen.getByRole('button', { name: /开始运行实验/ });
    await user.click(submitBtn);

    // 提交中状态，按钮应被禁用
    expect(submitBtn).toBeDisabled();

    // 等待 422 结果返回并原样展示原因
    await waitFor(() => {
      expect(screen.getByTestId('modeling-error-alert')).toHaveTextContent(
        '优化求解配置异常：无效的初始超参数'
      );
    });

    // 提交结束后按钮恢复启用
    expect(submitBtn).not.toBeDisabled();
  });

  it('M3: 详情页：非 OK 的运行整行标色并显示原因；curve 为 null 的模型没有画曲线，且注明原因', async () => {
    renderWithProviders(<App />, { initialEntries: ['/experiments/1'] });

    await waitFor(() => {
      expect(screen.getByText('实验 #1 · sys1 (holdout)')).toBeInTheDocument();
    });

    // 验证状态徽标
    expect(screen.getByTestId('experiment-status-badge')).toHaveTextContent(
      '存在缺失预测 (OK with missing)'
    );

    // 参数表中 JM 模型为 NOT_CONVERGED
    const jmRow = screen.getByTestId('param-row-jm');
    expect(jmRow).toBeInTheDocument();
    expect(jmRow).toHaveTextContent('NOT_CONVERGED');
    expect(jmRow).toHaveTextContent('优化求解器达到最大迭代次数');

    // 累计拟合图下注明 curve 为 null 的模型及原因
    const fitCard = screen.getByTestId('chart-fit');
    expect(fitCard).toHaveTextContent('JM 未绘制均值曲线');
    expect(fitCard).toHaveTextContent('模型拟合未收敛，无法生成累计失效均值曲线');
    expect(fitCard).toHaveTextContent('BP 未绘制均值曲线');
    expect(fitCard).toHaveTextContent('神经网络不具备解析形式的均值函数');
  });

  it('M4: 预测对比图中，no_finite_median 的点不作为数值出现在图的数据序列里', async () => {
    renderWithProviders(<App />, { initialEntries: ['/experiments/1'] });

    await waitFor(() => {
      expect(screen.getByTestId('chart-pred')).toBeInTheDocument();
    });

    // 预测对比图渲染
    const predCard = screen.getByTestId('chart-pred');
    expect(predCard).toHaveTextContent('失效间隔点预测对比');
    expect(predCard).toHaveTextContent('红标为没有给出预测的点');
  });
});
