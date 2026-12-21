/**
 * 端到端冒烟：真实前端 + 真实后端 + 临时 SQLite，不使用模拟数据
 */
import { test, expect, type Page } from '@playwright/test';

// 40 个间隔：前 20 个短、后 20 个长，用于走通流程，不代表真实失效记录
const INTERVALS = Array.from({ length: 40 }, (_, i) => 5 + ((i * 37) % 23) + (i >= 20 ? 40 : 0));
const csv = (text: string) => ({ name: 'demo.csv', mimeType: 'text/csv', buffer: Buffer.from(text) });

const upload = async (page: Page, name: string) => {
  await page.goto('/datasets');
  await page.getByText('＋ 导入外部数据').click();
  await page.getByLabel(/选择数据文件/).setInputFiles(csv(`gap\n${INTERVALS.join('\n')}\n`));
  await expect(page.getByTestId('upload-preview')).toContainText('共 40 行数据');
  await expect(page.getByTestId('upload-preview')).toContainText('建议口径：失效间隔');
  await page.getByLabel(/数据集名称/).fill(name);
  await page.getByRole('button', { name: '确认导入' }).click();
  await expect(page).toHaveURL(new RegExp(`/datasets/${name}$`));
};

test.beforeEach(({ page }) => {
  page.on('pageerror', (error) => {
    throw error;
  });
});

test('上传 → 体检 → 滚动实验 → 对比 → 诊断 → 结论卡', async ({ page }) => {
  await upload(page, 'e2e_demo');
  await expect(page.getByText('数据体检（只检查，不修改数据）')).toBeVisible();
  await expect(page.getByTestId('finding-sample_size')).toContainText('40 次失效');

  await page.goto('/modeling?dataset=e2e_demo');
  await page.getByRole('button', { name: '清空' }).click();
  await page.getByRole('checkbox', { name: /^GO/ }).check();
  await page.getByRole('checkbox', { name: /^MO/ }).check();
  await page.getByRole('radio', { name: /滚动一步/ }).check();
  await page.getByRole('button', { name: /开始运行实验/ }).click();
  await expect(page).toHaveURL(/\/experiments\/\d+$/, { timeout: 120_000 });
  await expect(page.getByTestId('param-row-GO')).toBeVisible();
  await expect(page.getByTestId('param-row-MO')).toBeVisible();
  const id = page.url().split('/').pop();

  await page.goto(`/experiments/${id}/compare`);
  await expect(page.getByRole('cell', { name: 'GO', exact: true }).first()).toBeVisible();
  await page.goto(`/diagnose?dataset=e2e_demo&experiment_id=${id}`);
  await expect(page.getByText(/u-plot/i).first()).toBeVisible();
  await page.goto('/conclusion?dataset=e2e_demo');
  await expect(page.getByRole('heading').first()).toBeVisible();
  await expect(page.getByRole('alert')).toHaveCount(0);
});

test('提交出错时提示出现在视野内', async ({ page }) => {
  await page.goto('/modeling?dataset=sys1');
  await page.getByRole('button', { name: '清空' }).click();
  await page.getByRole('button', { name: /开始运行实验/ }).click();
  await expect(page.getByTestId('modeling-error-alert')).toBeInViewport();
});

test('不能导入的口径在上传前就说明原因', async ({ page }) => {
  await page.goto('/datasets');
  await page.getByText('＋ 导入外部数据').click();
  await page.getByLabel(/选择数据文件/).setInputFiles(csv('gap\n9\n2\n5\n'));
  await expect(page.getByTestId('upload-preview')).toBeVisible();
  await page.getByLabel(/数据口径/).selectOption('failure_times');
  await expect(page.getByTestId('upload-preview')).toContainText('从不下降');
});

test('数据页按趋势筛选：各类别数量与真实接口一致', async ({ page, request }) => {
  const rows: { name: string; trend: string }[] = await (
    await request.get('/datasets', { headers: { accept: 'application/json' } })
  ).json();
  await page.goto('/datasets');
  const table = page.getByTestId('dataset-table');
  await expect(table.getByText('tohma', { exact: true })).toBeVisible();
  for (const trend of ['GROWTH', 'S_SHAPED', 'STABLE', 'DECAY']) {
    const expected = rows.filter((row) => row.trend === trend);
    expect(expected.length).toBeGreaterThan(0);
    await page.getByRole('combobox').selectOption(trend);
    await expect(table.getByRole('button', { name: '详情 →' })).toHaveCount(expected.length);
    await expect(table.getByText(expected[0].name, { exact: true })).toBeVisible();
  }
});

test('上传的数据集可以删除，之后能用同名重新导入', async ({ page }) => {
  page.on('dialog', (dialog) => void dialog.accept());
  await upload(page, 'e2e_delete');
  await page.goto('/datasets');
  await page.getByRole('button', { name: '删除 e2e_delete' }).click();
  await expect(page.getByTestId('dataset-table').getByText('e2e_delete', { exact: true })).toHaveCount(0);
  await upload(page, 'e2e_delete');
});

test('后台实验可以取消，且不留下记录', async ({ page }) => {
  await page.goto('/modeling?dataset=sys1');
  await page.getByRole('button', { name: '清空' }).click();
  await page.getByRole('checkbox', { name: /^BP/ }).check();
  await page.getByRole('radio', { name: /滚动一步/ }).check();
  await page.getByRole('button', { name: /开始运行实验/ }).click();
  await page.getByRole('button', { name: '取消实验' }).click();
  await expect(page.getByTestId('job-progress')).toContainText('已取消', { timeout: 60_000 });
  await expect(page.getByTestId('job-progress')).toContainText('没有保存任何结果');
  const stored = await (await page.request.get('http://127.0.0.1:8000/experiments')).json();
  expect(stored.filter((row: { dataset: string }) => row.dataset === 'sys1')).toEqual([]);
});

test('自定义公式：不可能的公式被拒绝，合格的可以启用', async ({ page }) => {
  await page.goto('/custom');
  await page.getByLabel('模型名称').fill('e2e_power');
  await page.getByLabel('均值函数').fill('a*exp(-b*t)');
  await page.getByRole('button', { name: '准入测试' }).click();
  await expect(page.getByText('准入测试：未通过')).toBeVisible();
  await page.getByLabel('均值函数').fill('a*t^b');
  await page.getByRole('button', { name: '准入测试' }).click();
  await expect(page.getByText('准入测试：通过')).toBeVisible();
  await page.getByRole('button', { name: '保存并启用' }).click();
  await expect(page.getByRole('cell', { name: 'e2e_power' })).toBeVisible();
});

test('建模页显示自定义模型的简介，并可以删除', async ({ page }) => {
  page.on('dialog', (dialog) => void dialog.accept());
  const url = 'http://127.0.0.1:8000/custom-models';
  expect((await page.request.post(url, { data: { key: 'e2e_remove', expression: 'a*(1-exp(-b*t^c))' } })).status()).toBe(201);
  await page.goto('/modeling?dataset=sys1');
  const box = page.getByRole('checkbox', { name: /e2e_remove/i });
  await box.check();
  await expect(page.getByText('广义 GO（Weibull）')).toBeVisible();
  await expect(page.getByRole('button', { name: '删除模型 go', exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: '删除模型 e2e_remove' }).click();
  await expect(box).toHaveCount(0);
  const left: { key: string }[] = await (await page.request.get(url)).json();
  expect(left.map((m) => m.key)).not.toContain('e2e_remove');
});

test('各页面都能打开，没有脚本错误', async ({ page }) => {
  for (const path of ['/questions', '/datasets', '/datasets/sys1', '/modeling', '/custom', '/experiments', '/compare', '/diagnose', '/audit', '/conclusion']) {
    await page.goto(path);
    await expect(page.locator('.page-title').first()).toBeVisible();
  }
});

test('介绍页：从导航进入，能渲染到结尾并回到工作台', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('/questions');
  await page.getByRole('link', { name: '介绍' }).click();
  await expect(page).toHaveURL(/intro\.html$/);
  await expect(page.getByRole('heading', { level: 1 })).toContainText('下一次失效');
  // 有 WebGL 时渲染场景，没有时显示图文版，两种都要能用
  await expect(page.locator('html')).toHaveClass(/ready|no-gl/);
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  const enter = page.getByRole('link', { name: '打开工作台' });
  await expect(enter).toBeVisible({ timeout: 30_000 });
  await enter.click();
  await expect(page).toHaveURL(/questions$/);
  expect(errors).toEqual([]);
});

test('介绍页：没有 WebGL 时显示完整图文', async ({ page }) => {
  await page.addInitScript(() => {
    HTMLCanvasElement.prototype.getContext = (() => null) as typeof HTMLCanvasElement.prototype.getContext;
  });
  await page.goto('/intro.html');
  await expect(page.locator('html')).toHaveClass(/no-gl/);
  for (const title of ['136 次失效', '失效来得越来越慢', '八个模型', '现在能发布吗']) {
    await expect(page.getByRole('heading', { name: new RegExp(title) })).toBeVisible();
  }
  await expect(page.getByRole('link', { name: '打开工作台' })).toBeVisible();
});

test('介绍页进入工作台：播放过渡动画，可按 Esc 跳过', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('/intro.html');
  await page.getByRole('link', { name: '进入工作台' }).click();
  // 地址里的 from=intro 用过即去掉，刷新不会重播
  await expect(page).toHaveURL(/\/questions$/);
  const splash = page.getByTestId('workbench-splash');
  await expect(splash).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(splash).toHaveCount(0);
  await expect(page.locator('.page-title').first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.style.overflow)).toBe('');
  expect(errors).toEqual([]);
});

test('过渡动画不跳过也会自己结束，露出工作台', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('/questions?from=intro');
  await expect(page.getByTestId('workbench-splash')).toBeVisible();
  await expect(page.getByTestId('workbench-splash')).toHaveCount(0, { timeout: 15_000 });
  await expect(page.locator('.page-title').first()).toBeVisible();
  expect(await page.evaluate(() => getComputedStyle(document.getElementById('root')!).opacity)).toBe('1');
  expect(errors).toEqual([]);
});

test('数字核对接口使用真实实验详情，并标记弱匹配', async ({ request }) => {
  const api = 'http://127.0.0.1:8000/experiments';
  const created = await request.post(api, {
    data: { dataset: 'ntds', models: ['go'], mode: 'holdout', n_train: 26, n_test: 5 },
  });
  expect(created.status()).toBe(201);
  const { id } = await created.json();
  const checked = await request.post(api + '/' + id + '/check-text', {
    data: { text: '模型参数 33.9935，训练 26 点。' },
  });
  expect(checked.ok()).toBeTruthy();
  expect(await checked.json()).toMatchObject({
    n_matched: 2,
    n_weak: 1,
    matches: [
      { text: '33.9935', weak: false, source: '$.runs[0].params.a' },
      { text: '26', weak: true },
    ],
  });
});

test('求解演示显示 ISS 剖面起点和 GM 教材窗口', async ({ page }, testInfo) => {
  await page.goto('/diagnose?dataset=ntds');
  const iss = page.getByTestId('trace-iss');
  await iss.getByRole('button', { name: '查看求解轨迹' }).click();
  await expect(iss.getByTestId('solver-step')).toContainText('起点');
  await expect(iss.getByRole('option')).toHaveCount(21);
  await iss.getByRole('button', { name: '下一步' }).click();
  await expect(iss.getByTestId('solver-step')).toContainText('迭代');
  const gm = page.getByTestId('gm11-walkthrough');
  await gm.getByRole('button', { name: '开始分步演示' }).click();
  await expect(gm.getByText('窗口内的原始失效时刻', { exact: false })).toBeVisible();
  await gm.getByRole('button', { name: '展开下一步' }).click();
  await expect(gm.getByText('一次累加', { exact: false })).toBeVisible();
  await testInfo.attach('solver-trace', { body: await iss.screenshot(), contentType: 'image/png' });
  await testInfo.attach('gm11-steps', { body: await gm.screenshot(), contentType: 'image/png' });
});

test('模拟实验走实际后台队列并展示覆盖率', async ({ page }) => {
  await page.goto('/simulation');
  await expect(page.getByRole('heading', { name: '模拟实验室' })).toBeVisible();
  await page.getByLabel('重复次数').fill('5');
  await page.getByRole('button', { name: '运行模拟' }).click();
  await expect(page.getByRole('status')).toContainText('已完成');
  await expect(page.getByRole('heading', { name: '模拟数据 · 覆盖率' })).toBeVisible();
  await expect(page.getByRole('columnheader', { name: 'Wald · 全样本' })).toBeVisible();
});


test('实验详情下载可复现 ZIP', async ({ request, page }) => {
  const response = await request.post('http://127.0.0.1:8000/experiments', {
    data: { dataset: 'ntds', models: ['go'], mode: 'holdout', n_train: 26, n_test: 5 },
  });
  expect(response.status()).toBe(201);
  const { id } = await response.json();
  await page.goto('/experiments/' + id);
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: '下载可复现包' }).click();
  const archive = await download;
  expect(archive.suggestedFilename()).toBe('experiment-' + id + '-bundle.zip');
  expect(await archive.failure()).toBeNull();
});

test('助手未配置时实验详情照常可用', async ({ request, page }) => {
  const created = await request.post('http://127.0.0.1:8000/experiments', {
    data: { dataset: 'ntds', models: ['go'], mode: 'holdout', n_train: 26, n_test: 5 },
  });
  expect(created.status()).toBe(201);
  const { id } = await created.json();
  await page.goto('/experiments/' + id);
  await expect(page.getByTestId('param-row-GO')).toBeVisible();
  await expect(page.getByTestId('assistant-panel')).toContainText('未配置 DeepSeek 密钥，此功能关闭');
  await expect(page.getByRole('button', { name: '发送给 DeepSeek' })).toHaveCount(0);
});


test('离线模型推荐：选定、运行、入库并在新实验中使用', async ({ page, request }) => {
  await page.goto('/custom#model-advisor');
  const advisor = page.locator('#model-advisor');
  await expect(advisor.getByText('AI 未启用，仍可使用离线模型库。')).toBeVisible();
  await advisor.getByLabel('推荐数据集').selectOption('tohma');
  await advisor.getByLabel('推荐训练点数').fill('83');
  await advisor.getByLabel('S 型过程').check();
  await advisor.getByRole('button', { name: '开始模型推荐' }).click();
  await expect(advisor.getByRole('heading', { name: '候选模型' })).toBeVisible({ timeout: 90_000 });
  await advisor.getByRole('button', { name: '选定并运行', disabled: false }).first().click();
  await expect(advisor.getByRole('link', { name: '查看选定后的实验结果' })).toBeVisible();
  const href = await advisor.getByRole('link', { name: '查看选定后的实验结果' }).getAttribute('href');
  const url = 'http://127.0.0.1:8000';
  const detail = await (await request.get(url + href)).json();
  const key = detail.spec.selection.model_key;
  let models = await (await request.get(url + '/models')).json();
  expect(models.some((row: { key: string }) => row.key === key)).toBe(false);
  await advisor.getByRole('button', { name: '加入模型库' }).click();
  await expect(advisor.getByText('已加入模型库 · ' + key)).toBeVisible();
  models = await (await request.get(url + '/models')).json();
  expect(models.some((row: { key: string }) => row.key === key)).toBe(true);
  const rerun = await request.post(url + '/experiments', {
    data: { dataset: 'tohma', models: [key], mode: 'holdout', n_train: 83, n_test: 5 },
  });
  expect(rerun.status()).toBe(201);
  await page.goto(href!);
  await expect(page.getByText(/选定之后的评估/)).toBeVisible();
});

test('横向报告尚未生成时提示运行 CLI', async ({ page }) => {
  await page.goto('/datasets');
  await page.getByRole('link', { name: '横向报告' }).click();
  await expect(page.getByRole('heading', { name: '多数据集滚动评测' })).toBeVisible();
  await expect(page.getByRole('status')).toContainText('rlab survey --out reports/survey');
});


test('批注刷新后保留并可导出讲稿', async ({ page }) => {
  await page.goto('/datasets/ntds');
  const chart = page.getByTestId('chart-cumulative');
  await chart.getByText('本人批注', { exact: true }).click();
  await chart.getByLabel('批注正文').fill('本次汇报重点');
  await chart.getByRole('button', { name: '保存批注' }).click();
  await expect(chart.getByText('本次汇报重点', { exact: true })).toBeVisible();
  await page.reload();
  await chart.getByText('本人批注', { exact: true }).click();
  await expect(chart.getByText('本次汇报重点', { exact: true })).toBeVisible();
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: '导出讲稿' }).click();
  const talk = await download;
  expect(talk.suggestedFilename()).toBe('reliabilitylab-talk.md');
  expect(await talk.failure()).toBeNull();
});
