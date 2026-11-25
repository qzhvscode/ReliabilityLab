/**
 * 第 6 周 G6.2 可靠性结论卡页验收测试 (K1 - K4)
 *
 * 覆盖任务卡约定的 4 项核心测试：
 * - K1: 输入校验：R* 必须在 (0,1) 内；B 超过 1000 时提示（只校验输入，不做科学计算）
 * - K2: MO 的剩余错误数显示“不适用”及原因；value = 0 且为“已达标”时显示徽标；区间端点为 null 时显示“无”
 * - K3: reliable = false 时显示警示条；请求进行中时按钮被禁用
 * - K4: 接口返回 422（例如对 BP 请求结论卡）时，显示 error.message
 */

import { describe, it, expect } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse, delay } from 'msw';
import { server } from '../mocks/server';
import { renderWithProviders } from './test-utils';
import { App } from '../App';

describe('G6.2 可靠性结论卡页验收测试 (K1 - K4)', () => {
  it('K1: 输入校验：R* 必须在 (0,1) 内；B 超过 1000 时提示', async () => {
    const user = userEvent.setup();
    renderWithProviders(<App />, { initialEntries: ['/conclusion?dataset=sys1'] });

    await waitFor(() => {
      expect(screen.getByTestId('input-target-reliability')).toBeInTheDocument();
    });

    const relInput = screen.getByTestId('input-target-reliability');
    const bootInput = screen.getByTestId('input-bootstrap');
    const submitBtn = screen.getByTestId('submit-conclusion-btn');

    // 1. 非法 R* = 1.2（不在 (0, 1) 内）
    await user.clear(relInput);
    await user.type(relInput, '1.2');
    await user.click(submitBtn);

    await waitFor(() => {
      expect(screen.getByTestId('conclusion-validation-error')).toHaveTextContent(
        /目标可靠度 R\* 必须在开区间 \(0, 1\) 内/
      );
    });

    // 2. 合法 R* = 0.9，但 B = 1500（超过 1000 上限）
    await user.clear(relInput);
    await user.type(relInput, '0.9');
    await user.clear(bootInput);
    await user.type(bootInput, '1500');
    await user.click(submitBtn);

    await waitFor(() => {
      expect(screen.getByTestId('conclusion-validation-error')).toHaveTextContent(
        /Bootstrap 重抽样次数 B 须为 1 至 1000 之间的整数/
      );
    });
  });

  it('K2: MO 的剩余错误数显示“不适用”及原因；value = 0 且为“已达标”时显示徽标；区间端点为 null 时显示“无”', async () => {
    const user = userEvent.setup();
    renderWithProviders(<App />, { initialEntries: ['/conclusion?dataset=sys1'] });

    // 验证 GO 卡片先载入，且包含：
    // 1) time_to_target_reliability 的 Delta 上限为 null 显示“无”
    // 2) time_to_target_intensity value=0 且已达标显示“已达标”徽标
    await waitFor(() => {
      expect(screen.getByTestId('conclusion-card-go')).toBeInTheDocument();
    });

    const goTable = screen.getByTestId('conclusion-table-go');
    expect(goTable).toHaveTextContent('[420, 无]');
    expect(screen.getByTestId('reached-badge-time_to_target_intensity')).toHaveTextContent('已达标');

    // 勾选 MO 并取消 GO，提交切换为 MO 结论卡
    const goCheckbox = screen.getByTestId('model-option-go').querySelector('input')!;
    const moCheckbox = screen.getByTestId('model-option-mo').querySelector('input')!;
    await user.click(moCheckbox);
    await user.click(goCheckbox);
    await user.click(screen.getByTestId('submit-conclusion-btn'));

    // 验证 MO 的剩余错误数显示“不适用”及原因
    await waitFor(() => {
      expect(screen.getByTestId('conclusion-card-mo')).toBeInTheDocument();
    });

    const moTable = screen.getByTestId('conclusion-table-mo');
    expect(moTable).toHaveTextContent('不适用');
    expect(moTable).toHaveTextContent('MO 为无界 NHPP 模型');
  });

  it('K3: reliable = false 时显示警示条；请求进行中时按钮被禁用', async () => {
    const user = userEvent.setup();

    // 为测试请求进行中禁用按钮，给 GET /datasets/:name/conclusion 加上可控延迟
    server.use(
      http.get('/datasets/:name/conclusion', async ({ request }) => {
        await delay(150);
        const url = new URL(request.url);
        const model = (url.searchParams.get('model') || 'iss').toLowerCase();
        return HttpResponse.json({
          dataset: 'sys1',
          model,
          status: 'ok',
          n: 136,
          end_time: 88682,
          censored: false,
          mission: 500,
          target_reliability: 0.9,
          target_intensity: null,
          quantities: [
            {
              key: 'time_to_target_reliability',
              label: '达到目标可靠度还需测试时间',
              unit: 'cpu_seconds',
              value: 0,
              delta: null,
              bootstrap: { lower: 0, upper: 0 },
              note: '已达标：当前可靠度已达到目标值',
            },
          ],
          bootstrap: {
            b: 200,
            failed: 58,
            seed: 0,
            reliable: false,
            elapsed_s: 3.4,
          },
          assumptions: ['NHPP 假设成立'],
          warnings: [], findings: [],
        });
      })
    );

    renderWithProviders(<App />, { initialEntries: ['/conclusion?dataset=sys1&model=iss'] });

    // 验证请求进行中按钮被禁用
    const submitBtn = screen.getByTestId('submit-conclusion-btn');
    expect(submitBtn).toBeDisabled();

    // 等待响应返回后，验证警示条出现且按钮恢复可用
    await waitFor(() => {
      expect(screen.getByTestId('bootstrap-unreliable-alert')).toHaveTextContent(
        'bootstrap 失败比例超过 20%，区间不可靠'
      );
      expect(submitBtn).not.toBeDisabled();
    });

    // 确认已达标高亮徽标也正常显示
    expect(screen.getByTestId('highlight-badge-reached')).toHaveTextContent('已达标');

    // 验证可重新点击提交
    await user.click(submitBtn);
    expect(submitBtn).toBeDisabled();
    await waitFor(() => {
      expect(submitBtn).not.toBeDisabled();
    });
  });

  it('K4: 接口返回 422（例如对 BP 请求结论卡）时，显示 error.message', async () => {
    renderWithProviders(<App />, { initialEntries: ['/conclusion?dataset=sys1&model=bp'] });

    await waitFor(() => {
      const errAlert = screen.getByTestId('conclusion-api-error');
      expect(errAlert).toBeInTheDocument();
      expect(errAlert).toHaveTextContent(
        '模型 BP 不支持结论卡分析，仅支持经典模型 JM、GO、MO、ISS'
      );
    });
  });
});
