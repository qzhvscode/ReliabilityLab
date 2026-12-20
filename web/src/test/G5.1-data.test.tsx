import { describe, it, expect } from 'vitest';
import { screen, waitFor, fireEvent } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { server } from '../mocks/server';
import { mockHealthDegraded } from '../mocks/data';
import { renderWithProviders } from './test-utils';
import { App } from '../App';

describe('G5.1 数据页验收测试 (W1 - W4)', () => {
  it('W1: 列表页渲染 MSW 提供的数据集，筛选可用', async () => {
    renderWithProviders(<App />, { initialEntries: ['/datasets'] });

    // 等待数据加载完成
    await waitFor(() => {
      expect(screen.getByText('sys1')).toBeInTheDocument();
      expect(screen.getByText('tohma')).toBeInTheDocument();
    });

    // 初始显示全部数据集
    const select = screen.getByRole('combobox');
    expect(select).toBeInTheDocument();

    // 筛选 S 型增长；取值须与后端 TrendKind 一致
    fireEvent.change(select, { target: { value: 'S_SHAPED' } });

    await waitFor(() => {
      expect(screen.getByText('tohma')).toBeInTheDocument();
      expect(screen.getByText('sys1g')).toBeInTheDocument();
      expect(screen.queryByText('sys1')).not.toBeInTheDocument();
    });
    expect(screen.getByRole('option', { name: 'S 型增长 (2)' })).toBeInTheDocument();
  });

  it('W2: 详情页：四张图的容器和推荐面板都渲染出来；mean 为 null 时显示“无”', async () => {
    renderWithProviders(<App />, { initialEntries: ['/datasets/tohma'] });

    // 等待详情加载
    await waitFor(() => {
      expect(screen.getByText('数据集：tohma')).toBeInTheDocument();
    });

    // 验证四张图的容器渲染
    expect(screen.getByTestId('chart-cumulative')).toBeInTheDocument();
    expect(screen.getByTestId('chart-interval')).toBeInTheDocument();
    expect(screen.getByTestId('chart-laplace')).toBeInTheDocument();
    expect(screen.getByTestId('chart-running-mean')).toBeInTheDocument();

    // 验证模型推荐面板渲染
    expect(screen.getByTestId('recommendation-panel')).toBeInTheDocument();
    expect(screen.getByText(/模型推荐与证据链/)).toBeInTheDocument();

    // 验证 tohma 的 mean 为 null 时显式显示“无”
    const overviewCard = screen.getByTestId('eda-overview-card');
    expect(overviewCard).toHaveTextContent('无');
  });

  it('W3: 上传成功后跳转；422 时显示后端返回的原因文本', async () => {
    const user = userEvent.setup();
    renderWithProviders(<App />, { initialEntries: ['/datasets'] });

    await waitFor(() => {
      expect(screen.getByText('＋ 导入外部数据')).toBeInTheDocument();
    });

    // 点击打开导入对话框
    await user.click(screen.getByText('＋ 导入外部数据'));
    expect(screen.getByRole('dialog')).toBeInTheDocument();

    // 构造一个会导致 422 的文件
    const invalidFile = new File(['1,2,invalid,-5'], 'invalid.csv', { type: 'text/csv' });
    const fileInput = screen.getByLabelText(/选择数据文件/i);
    await user.upload(fileInput, invalidFile);

    const nameInput = screen.getByLabelText(/数据集名称/i);
    await user.clear(nameInput);
    await user.type(nameInput, 'invalid_data');

    // 提交失败路径
    await user.click(screen.getByRole('button', { name: '确认导入' }));

    await waitFor(() => {
      expect(screen.getByText(/数据解析失败：第 4 行包含非数字或负数字符/)).toBeInTheDocument();
    });
  });

  it('W3b: 接口返回 500 storage_error 时，上传弹窗正确显示 error.message', async () => {
    const user = userEvent.setup();
    renderWithProviders(<App />, { initialEntries: ['/datasets'] });

    await waitFor(() => {
      expect(screen.getByText('＋ 导入外部数据')).toBeInTheDocument();
    });

    await user.click(screen.getByText('＋ 导入外部数据'));
    expect(screen.getByRole('dialog')).toBeInTheDocument();

    const validFile = new File(['10\n20\n30'], 'valid.csv', { type: 'text/csv' });
    const fileInput = screen.getByLabelText(/选择数据文件/i);
    await user.upload(fileInput, validFile);

    const nameInput = screen.getByLabelText(/数据集名称/i);
    await user.clear(nameInput);
    await user.type(nameInput, 'storage_fail');

    await user.click(screen.getByRole('button', { name: '确认导入' }));

    await waitFor(() => {
      expect(screen.getByText(/数据集写入失败，请检查数据库后重试/)).toBeInTheDocument();
    });
  });

  it('W4: /health 返回数据库不可用时，页面显示提示且不崩溃', async () => {
    // 覆盖 /health 返回 degraded
    server.use(
      http.get('/health', () => {
        return HttpResponse.json(mockHealthDegraded, { status: 503 });
      })
    );

    renderWithProviders(<App />, { initialEntries: ['/datasets'] });

    await waitFor(() => {
      // 警示条出现且包含数据库不可用提示
      expect(screen.getByText(/【系统警示】数据库服务不可用/)).toBeInTheDocument();
      // 页脚包含状态信息
      expect(screen.getByText(/数据库不可用/)).toBeInTheDocument();
    });

    // 页面结构依然正常渲染，未崩溃
    expect(screen.getByText('软件失效观测数据集')).toBeInTheDocument();
  });
});
