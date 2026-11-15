/**
 * API 客户端封装
 * 统一处理错误响应（409、413、422、503 等）并透传后端 detail 原因
 */

import type {
  DatasetDetail,
  DatasetObservations,
  DatasetRecommendation,
  DatasetSummary,
  ExperimentCreated,
  ExperimentDetail,
  ExperimentRequest,
  ExperimentSummary,
  HealthResponse,
  ModelInfo,
  PredictionOut,
} from '../types/api';

const API_BASE = import.meta.env.VITE_API_BASE || '';

async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const url = `${API_BASE}${endpoint}`;
  const headers = new Headers(options.headers || {});

  const isFormData =
    options.body instanceof FormData ||
    (options.body && typeof options.body === 'object' && options.body.constructor?.name === 'FormData');

  if (!isFormData && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  if (!headers.has('Accept')) {
    headers.set('Accept', 'application/json');
  }

  const response = await fetch(url, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let errorDetail = `请求失败 (${response.status})`;
    let bodyData: any = null;
    try {
      bodyData = await response.json();
      // 后端 /health 在数据库不可用时返回 503 及 HealthResponse JSON
      if (endpoint === '/health' && bodyData && bodyData.database) {
        return bodyData as T;
      }
      if (typeof bodyData.detail === 'string') {
        errorDetail = bodyData.detail;
      } else if (Array.isArray(bodyData.detail)) {
        errorDetail = bodyData.detail.map((d: any) => d.msg || JSON.stringify(d)).join('; ');
      }
    } catch {
      errorDetail = response.statusText || errorDetail;
    }
    const error = new Error(errorDetail);
    (error as any).status = response.status;
    (error as any).bodyData = bodyData;
    throw error;
  }

  return response.json();
}

export const api = {
  // 健康状态
  getHealth: () => request<HealthResponse>('/health'),

  // 数据集
  getDatasets: () => request<DatasetSummary[]>('/datasets'),
  getDatasetDetail: (name: string) => request<DatasetDetail>(`/datasets/${name}`),
  getDatasetObservations: (name: string) =>
    request<DatasetObservations>(`/datasets/${name}/observations`),
  getDatasetRecommendation: (name: string) =>
    request<DatasetRecommendation>(`/datasets/${name}/recommendation`),

  // 数据集上传
  uploadDataset: (formData: FormData) => {
    const headers: Record<string, string> = {};
    const name = formData.get('name');
    if (typeof name === 'string') {
      headers['x-dataset-name'] = name;
    }
    const file = formData.get('file') as any;
    if (file && typeof file.name === 'string') {
      headers['x-file-name'] = file.name;
    }
    return request<DatasetDetail>('/datasets', {
      method: 'POST',
      body: formData,
      headers,
    });
  },

  // 模型注册表
  getModels: () => request<ModelInfo[]>('/models'),

  // 实验
  createExperiment: (spec: ExperimentRequest) =>
    request<ExperimentCreated>('/experiments', {
      method: 'POST',
      body: JSON.stringify(spec),
    }),
  getExperiments: (limit = 20) =>
    request<ExperimentSummary[]>(`/experiments?limit=${limit}`),
  getExperimentDetail: (id: number | string) =>
    request<ExperimentDetail>(`/experiments/${id}`),
  getExperimentPredictions: (id: number | string, model?: string) => {
    const q = model ? `?model=${encodeURIComponent(model)}` : '';
    return request<PredictionOut[]>(`/experiments/${id}/predictions${q}`);
  },
};
