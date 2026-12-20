/**
 * 模拟数据，非计算结果
 * MSW 2 请求处理程序，用于开发与测试
 */

import { http, HttpResponse } from 'msw';
import {
  mockDatasetSys1Detail,
  mockDatasetsList,
  mockDatasetTohmaDetail,
  mockExperimentCreated,
  mockExperimentDetail,
  mockExperimentsList,
  mockHealthOk,
  mockModelsList,
  mockSys1Observations,
  mockSys1Predictions,
  mockSys1Recommendation,
  mockTohmaObservations,
  mockTohmaRecommendation,
} from './data';
import {
  mockSys1ConclusionGo,
  mockSys1ConclusionJm,
  mockSys1ConclusionMo,
  mockUnreliableBootstrapConclusion,
} from './conclusionMockData';
import {
  mockHppProfile,
  mockSys1Comparison,
  mockSys1Prequential,
  mockSys1ProfileGo,
} from './w6MockData';
import { mockAudit, mockFindings, mockSensitivity } from './insightsMockData';
import type { DatasetDetail, DatasetSummary } from '../types/api';

// 运行时存储上传的数据集
const mockJob = {
  id: 'job1', dataset: 'sys1', mode: 'rolling', models: ['go', 'mo'], status: 'running',
  done: 30, total: 120, model: 'GO', created_at: '2026-11-25T00:00:00Z', started_at: '2026-11-25T00:00:00Z',
  finished_at: null, experiment_id: null, error: null, cancel_requested: false,
};
const mockPreview = {
  n_rows: 3, has_header: true, columns: ['gap'], column: 0, sample: [['5'], ['2'], ['9']],
  suggested_kind: 'interfailure_times', confidence: 'low', reason: '模拟：请对照来源确认。',
  kinds: [
    { data_kind: 'interfailure_times', error: null, findings: [] },
    { data_kind: 'failure_times', error: '模拟：时刻下降', findings: [] },
    { data_kind: 'grouped_counts', error: null, findings: [] },
  ],
};
const uploadedDatasets = new Map<string, DatasetDetail>();

export const handlers = [
  // 泄漏审计与敏感性（模拟）
  http.get('/datasets/:name/audit', ({ params }) =>
    params.name === 'bad'
      ? HttpResponse.json({ error: { code: 'invalid_parameter', message: '窗口不合法', field: 'n_train', detail: null } }, { status: 422 })
      : HttpResponse.json(mockAudit)
  ),
  http.get('/datasets/:name/sensitivity', () => HttpResponse.json(mockSensitivity)),

  // 自定义公式（模拟）
  http.get('/custom-models', () => HttpResponse.json([])),
  http.post('/custom-models/check', async ({ request }) => {
    const body = (await request.json()) as { key: string; expression: string };
    const admitted = !body.expression.includes('bad');
    return HttpResponse.json({
      ...body, params: ['a', 'b'], admitted,
      checks: [{ code: 'mean', title: '均值函数与强度一致', passed: admitted, skipped: false, detail: admitted ? '' : '模拟：出现下降' }],
    });
  }),
  http.post('/custom-models', async ({ request }) => HttpResponse.json({
    ...((await request.json()) as object), display_name: '自定义公式', description: '模拟简介',
  }, { status: 201 })),

  // 后台实验、上传预览与数据体检（模拟）
  http.post('/experiment-jobs', () => HttpResponse.json(mockJob, { status: 202 })),
  http.get('/experiment-jobs', () => HttpResponse.json([])),
  http.get('/experiment-jobs/:id', () => HttpResponse.json(mockJob)),
  http.delete('/experiment-jobs/:id', () => HttpResponse.json({ ...mockJob, cancel_requested: true })),
  http.post('/datasets/preview', () => HttpResponse.json(mockPreview)),
  http.get('/datasets/:name/health', () => HttpResponse.json({ findings: mockFindings })),

  // 规则解读（模拟）
  http.get('/datasets/:name/insights', () => HttpResponse.json({ findings: mockFindings })),
  http.get('/experiments/:id/insights', () => HttpResponse.json({ findings: mockFindings })),

  // /health
  http.get('/health', () => {
    return HttpResponse.json(mockHealthOk);
  }),

  // /datasets
  http.get('/datasets', () => {
    const list: DatasetSummary[] = [
      ...mockDatasetsList,
      ...Array.from(uploadedDatasets.values()).map((d) => ({
        name: d.name,
        data_kind: d.data_kind,
        unit: d.unit,
        n_failures: d.n,
        censored: d.censored,
        trend: d.trend.category,
        recommended_families: d.trend.recommended_families,
        source: 'upload' as const,
      })),
    ];
    return HttpResponse.json(list);
  }),

  // POST /datasets (上传)
  http.post('/datasets', async ({ request }) => {
    let name: string | null = null;
    let dataKind = 'interfailure_times';
    let unit = 'seconds';
    let isInvalid = false;
    let hasFile = true;

    try {
      const formData = await request.formData();
      name = formData.get('name') as string | null;
      dataKind = (formData.get('data_kind') as string | null) || 'interfailure_times';
      unit = (formData.get('unit') as string | null) || 'seconds';
      const file = formData.get('file');
      if (!file) {
        hasFile = false;
      } else {
        const fname = typeof file === 'object' && file && 'name' in file ? (file as File).name : String(file);
        const text = file instanceof Blob ? await file.text() : '';
        if (fname.includes('invalid') || name === 'invalid_data' || text.includes('invalid')) {
          isInvalid = true;
        }
      }
    } catch {
      hasFile = false;
    }

    if (!name || !name.match(/^[a-z0-9_-]{1,40}$/)) {
      return HttpResponse.json(
        {
          error: {
            code: 'invalid_name',
            message: '名称格式不合法，须为 1-40 位小写字母、数字、下划线或短横线',
            field: 'name',
            detail: 'regex validation failed',
          },
        },
        { status: 422 }
      );
    }

    if (name === 'sys1' || name === 'tohma' || name === 'sys1g' || name === 'sys3') {
      return HttpResponse.json(
        {
          error: {
            code: 'duplicate_name',
            message: `数据集名称 "${name}" 与内置数据集重名`,
            field: 'name',
            detail: 'name collision with builtin dataset',
          },
        },
        { status: 409 }
      );
    }

    if (uploadedDatasets.has(name)) {
      return HttpResponse.json(
        {
          error: {
            code: 'duplicate_name',
            message: `数据集 "${name}" 已存在`,
            field: 'name',
            detail: 'dataset already exists in storage',
          },
        },
        { status: 409 }
      );
    }

    if (!hasFile) {
      return HttpResponse.json(
        {
          error: {
            code: 'empty_file',
            message: '上传文件不能为空',
            field: 'file',
            detail: 'no file provided in multipart payload',
          },
        },
        { status: 422 }
      );
    }

    if (isInvalid) {
      return HttpResponse.json(
        {
          error: {
            code: 'invalid_number',
            message: '数据解析失败：第 4 行包含非数字或负数字符',
            field: 'file',
            detail: 'row 4 value negative or not a number',
          },
        },
        { status: 422 }
      );
    }

    if (name === 'large_file') {
      return HttpResponse.json(
        {
          error: {
            code: 'file_too_large',
            message: '文件大小超出 1MB 限制',
            field: 'file',
            detail: 'file exceeds 1MB limit',
          },
        },
        { status: 413 }
      );
    }

    if (name === 'storage_fail') {
      return HttpResponse.json(
        {
          error: {
            code: 'storage_error',
            message: '数据集写入失败，请检查数据库后重试',
            field: null,
            detail: 'SQLAlchemyError: OperationalError disk I/O error',
          },
        },
        { status: 500 }
      );
    }

    const newDetail: DatasetDetail = {
      name,
      data_kind: dataKind || 'interfailure_times',
      unit: unit || 'seconds',
      n: 50,
      censored: false,
      mean: 120.5,
      median: 95.0,
      cv: 1.12,
      outlier_count: 2,
      zero_indices: [],
      divisible_by_60: 0.1,
      source: 'upload',
      trend: {
        category: 'GROWTH',
        threshold: 1.96,
        reasons: ['Laplace 末值 -2.35 显著小于 -1.96'],
        recommended_families: ['GO', 'JM'],
        peak_k: null,
        peak_u: null,
        segment_u: null,
      },
      laplace: [
        { k: 10, u: -0.5 },
        { k: 30, u: -1.8 },
        { k: 50, u: -2.35 },
      ],
      running_mean: [90, 105, 120.5],
    };

    uploadedDatasets.set(name, newDetail);
    return HttpResponse.json(newDetail, { status: 201 });
  }),

  // /datasets/{name}
  http.get('/datasets/:name', ({ params }) => {
    const { name } = params;
    if (name === 'sys1') {
      return HttpResponse.json(mockDatasetSys1Detail);
    }
    if (name === 'tohma') {
      return HttpResponse.json(mockDatasetTohmaDetail);
    }
    if (uploadedDatasets.has(name as string)) {
      return HttpResponse.json(uploadedDatasets.get(name as string));
    }
    return HttpResponse.json({ detail: `未知数据集: ${name}` }, { status: 422 });
  }),

  // /datasets/{name}/observations
  http.get('/datasets/:name/observations', ({ params }) => {
    const { name } = params;
    if (name === 'sys1') {
      return HttpResponse.json(mockSys1Observations);
    }
    if (name === 'tohma') {
      return HttpResponse.json(mockTohmaObservations);
    }
    if (uploadedDatasets.has(name as string)) {
      return HttpResponse.json({
        dataset: name,
        data_kind: 'interfailure_times',
        unit: 'seconds',
        end_time: 6000,
        events: Array.from({ length: 50 }, (_, i) => ({
          index: i + 1,
          time: (i + 1) * 120,
          interval: 120,
        })),
        groups: null,
      });
    }
    return HttpResponse.json({ detail: `未知数据集: ${name}` }, { status: 422 });
  }),

  // /datasets/{name}/recommendation
  http.get('/datasets/:name/recommendation', ({ params }) => {
    const { name } = params;
    if (name === 'sys1') {
      return HttpResponse.json(mockSys1Recommendation);
    }
    if (name === 'tohma') {
      return HttpResponse.json(mockTohmaRecommendation);
    }
    if (uploadedDatasets.has(name as string)) {
      return HttpResponse.json({
        ...mockSys1Recommendation,
        dataset: name as string,
      });
    }
    return HttpResponse.json({ detail: `未知数据集: ${name}` }, { status: 422 });
  }),

  // /models
  http.get('/models', () => {
    return HttpResponse.json(mockModelsList);
  }),

  // POST /experiments
  http.post('/experiments', async ({ request }) => {
    const body = (await request.json()) as Record<string, unknown>;
    if (!body || !body.dataset) {
      return HttpResponse.json({ detail: '缺少数据集参数' }, { status: 422 });
    }
    const models = body.models as string[] | undefined;
    if (!models || models.length === 0) {
      return HttpResponse.json({ detail: '必须至少选择一个模型' }, { status: 422 });
    }
    if (body.mode === 'holdout') {
      const train = (body.n_train as number) || 0;
      const test = (body.n_test as number) || 0;
      if (train + test > 136 && body.dataset === 'sys1') {
        return HttpResponse.json(
          { detail: `留出点数总和 ${train + test} 超出数据集样本量 136` },
          { status: 422 }
        );
      }
    }
    return HttpResponse.json(mockExperimentCreated, { status: 201 });
  }),

  // GET /experiments
  http.get('/experiments', () => {
    return HttpResponse.json(mockExperimentsList);
  }),

  // GET /experiments/{id}
  http.get('/experiments/:id', ({ params }) => {
    const { id } = params;
    if (id === '1') {
      return HttpResponse.json(mockExperimentDetail);
    }
    return HttpResponse.json({ detail: `未知实验 ID: ${id}` }, { status: 404 });
  }),

  // GET /experiments/{id}/predictions
  http.get('/experiments/:id/predictions', ({ params }) => {
    const { id } = params;
    if (id === '1') {
      return HttpResponse.json(mockSys1Predictions);
    }
    return HttpResponse.json({ detail: `未知实验 ID: ${id}` }, { status: 404 });
  }),

  // ==================== 第 6 周（W6）G6.2 结论卡接口 ====================
  http.get('/datasets/:name/conclusion', ({ params, request }) => {
    const { name } = params;
    const url = new URL(request.url);
    const model = (url.searchParams.get('model') || 'go').toLowerCase();
    const bootstrapStr = url.searchParams.get('bootstrap') || '200';
    const bootstrapB = Number(bootstrapStr);

    if (bootstrapB > 1000 || bootstrapB < 1) {
      return HttpResponse.json(
        {
          error: {
            code: 'invalid_parameter',
            message: 'bootstrap 次数必须在 1 至 1000 之间',
            field: 'bootstrap',
            detail: `bootstrap=${bootstrapB}`,
          },
        },
        { status: 422 }
      );
    }

    if (!['jm', 'go', 'mo', 'iss'].includes(model)) {
      return HttpResponse.json(
        {
          error: {
            code: 'unsupported_model',
            message: `模型 ${model.toUpperCase()} 不支持结论卡分析，仅支持经典模型 JM、GO、MO、ISS`,
            field: 'model',
            detail: `unsupported model: ${model}`,
          },
        },
        { status: 422 }
      );
    }

    const baseDataset = String(name);
    if (model === 'mo') {
      return HttpResponse.json({ ...mockSys1ConclusionMo, dataset: baseDataset });
    }
    if (model === 'jm') {
      return HttpResponse.json({ ...mockSys1ConclusionJm, dataset: baseDataset });
    }
    if (model === 'iss') {
      return HttpResponse.json({ ...mockUnreliableBootstrapConclusion, dataset: baseDataset });
    }
    return HttpResponse.json({ ...mockSys1ConclusionGo, dataset: baseDataset });
  }),

  // ==================== 第 6 周（W6）G6.1 新增接口 ====================

  // GET /experiments/{id}/comparison
  http.get('/experiments/:id/comparison', ({ params }) => {
    const { id } = params;
    if (id === '1' || id === 'rolling') {
      return HttpResponse.json(mockSys1Comparison);
    }
    return HttpResponse.json(
      {
        error: {
          code: 'unknown_experiment',
          message: `未找到实验 ID: ${id}`,
          field: null,
          detail: 'experiment not found',
        },
      },
      { status: 404 }
    );
  }),

  // GET /experiments/{id}/prequential
  http.get('/experiments/:id/prequential', ({ params, request }) => {
    const { id } = params;
    const url = new URL(request.url);
    const reference = url.searchParams.get('reference') || 'go';

    if (id === 'holdout_exp') {
      return HttpResponse.json(
        {
          error: {
            code: 'not_rolling',
            message: '诊断分析需要滚动一步评测（Rolling Step）实验，留出实验不适用',
            field: 'mode',
            detail: 'experiment mode is holdout',
          },
        },
        { status: 422 }
      );
    }

    if (id === 'legacy_exp') {
      return HttpResponse.json(
        {
          error: {
            code: 'prequential_unavailable',
            message: '该实验未记录序贯预测分布数据，请重新运行该实验',
            field: null,
            detail: 'missing u and logpdf columns',
          },
        },
        { status: 409 }
      );
    }

    if (id === '1' || id === 'rolling') {
      return HttpResponse.json({
        ...mockSys1Prequential,
        plr: {
          ...mockSys1Prequential.plr,
          reference: reference.toLowerCase(),
        },
      });
    }

    return HttpResponse.json(
      {
        error: {
          code: 'unknown_experiment',
          message: `未找到实验 ID: ${id}`,
          field: null,
          detail: 'experiment not found',
        },
      },
      { status: 404 }
    );
  }),

  // GET /datasets/{name}/profile
  http.get('/datasets/:name/profile', ({ params, request }) => {
    const { name } = params;
    const url = new URL(request.url);
    const model = (url.searchParams.get('model') || 'go').toLowerCase();

    if (name === 'hpp_sample') {
      return HttpResponse.json(mockHppProfile);
    }

    if (name === 'sys1') {
      return HttpResponse.json({
        ...mockSys1ProfileGo,
        model,
      });
    }

    return HttpResponse.json(
      {
        error: {
          code: 'unknown_dataset',
          message: `未找到数据集: ${name}`,
          field: 'name',
          detail: 'dataset not found',
        },
      },
      { status: 422 }
    );
  }),
];
