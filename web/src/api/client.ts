/**
 * API 客户端封装
 * 统一处理错误响应（409、413、422、503 等）并透传后端 detail 原因
 */

import type { components } from '../types/api.generated';
import type {
  AdmissionOut,
  AssistantRequest,
  AssistantResponse,
  AssistantStatus,
  CustomModelIn,
  CustomModelOut,
  Audit,
  Sensitivity,
  Comparison,
  Conclusion,
  DatasetDetail,
  DatasetObservations,
  DatasetRecommendation,
  DatasetSummary,
  ExperimentCreated,
  ExperimentDetail,
  ExperimentRequest,
  ExperimentSummary,
  GM11Steps,
  HealthResponse,
  Insights,
  JobOut,
  ModelInfo,
  PredictionOut,
  Prequential,
  Profile,
  SolverTrace,
  SurveySnapshot,
  SimulationJob,
  SimulationRequest,
  UploadPreview,
} from '../types/api';

export interface ApiErrorDetail {
  code?: string;
  message: string;
  field?: string | null;
  detail?: string;
}

export interface ApiError extends Error {
  status?: number;
  code?: string;
  field?: string | null;
  detailRaw?: string;
  bodyData?: unknown;
}

type Annotation = import('../types/api.generated').components['schemas']['AnnotationOut'];
type AnnotationCreate = import('../types/api.generated').components['schemas']['AnnotationCreate'];
export type AnnotationTarget = Omit<AnnotationCreate, 'body'>;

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
    let errorCode: string | undefined;
    let errorField: string | null = null;
    let detailRaw: string | undefined;
    let bodyData: Record<string, unknown> | null = null;

    try {
      bodyData = (await response.json()) as Record<string, unknown>;
      // 后端 /health 在数据库不可用时返回 503 及 HealthResponse JSON
      if (endpoint === '/health' && bodyData && bodyData.database) {
        return bodyData as unknown as T;
      }
      // 新规范（T5.4 契约）：{ error: { code, message, field, detail } }
      if (bodyData.error && typeof bodyData.error === 'object') {
        const errObj = bodyData.error as Record<string, unknown>;
        if (typeof errObj.message === 'string') {
          errorDetail = errObj.message;
        } else if (typeof errObj.detail === 'string') {
          errorDetail = errObj.detail;
        }
        if (typeof errObj.code === 'string') {
          errorCode = errObj.code;
        }
        if (typeof errObj.field === 'string') {
          errorField = errObj.field;
        }
        if (typeof errObj.detail === 'string') {
          detailRaw = errObj.detail;
        }
      } else if (typeof bodyData.detail === 'string') {
        // 兼容原 FastAPI 格式 {"detail": "..."}
        errorDetail = bodyData.detail;
      } else if (Array.isArray(bodyData.detail)) {
        errorDetail = (bodyData.detail as Array<{ msg?: string }>)
          .map((d) => d.msg || JSON.stringify(d))
          .join('; ');
      }
    } catch {
      errorDetail = response.statusText || errorDetail;
    }

    const error = new Error(errorDetail) as ApiError;
    error.status = response.status;
    error.code = errorCode;
    error.field = errorField;
    error.detailRaw = detailRaw;
    error.bodyData = bodyData;
    throw error;
  }

  if (response.status === 204) return null as T;
  return response.json();
}

type AdviceJob = components['schemas']['ModelAdviceJob'];
type AdviceRequest = components['schemas']['ModelAdviceRequest'];
type AdviceSelection = components['schemas']['ModelAdviceSelection'];
type AdviceModel = components['schemas']['StoredAdviceModel'];

const advicePath = (name: string, id?: string) =>
  '/datasets/' + encodeURIComponent(name) + '/model-advice-jobs' +
  (id ? '/' + encodeURIComponent(id) : '');

export const api = {
  getAnnotations: (target: AnnotationTarget) =>
    request<Annotation[]>('/annotations?' + new URLSearchParams(target)),
  addAnnotation: (body: AnnotationCreate) =>
    request<Annotation>('/annotations', { method: 'POST', body: JSON.stringify(body) }),
  changeAnnotation: (id: number, body: string) =>
    request<Annotation>('/annotations/' + id, { method: 'PATCH', body: JSON.stringify({ body }) }),
  removeAnnotation: (id: number) =>
    request<null>('/annotations/' + id, { method: 'DELETE' }),
  exportTalk: async (target: { dataset: string } | { experiment: string }) => {
    const response = await fetch(API_BASE + '/export/talk?' + new URLSearchParams(target), {
      headers: { Accept: 'text/markdown' },
    });
    if (!response.ok) throw new Error('讲稿导出失败（HTTP ' + response.status + '）');
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement('a');
    link.href = url;
    link.download = 'reliabilitylab-talk.md';
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
  },
  getSurvey: () => request<SurveySnapshot>('/survey'),
  async downloadExperimentBundle(id: number): Promise<void> {
    const endpoint = '/experiments/' + encodeURIComponent(id) + '/bundle';
    const response = await fetch(API_BASE + endpoint, { headers: { Accept: 'application/zip' } });
    if (!response.ok) {
      const data = await response.json().catch(() => null);
      throw new Error(data?.error?.message ?? ('下载失败（HTTP ' + response.status + '）'));
    }
    const url = URL.createObjectURL(await response.blob());
    try {
      const link = document.createElement('a');
      link.href = url;
      link.download = 'experiment-' + id + '-bundle.zip';
      document.body.appendChild(link);
      link.click();
      link.remove();
    } finally {
      window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
    }
  },
  startModelAdvice: (name: string, data: AdviceRequest) =>
    request<AdviceJob>(advicePath(name), { method: 'POST', body: JSON.stringify(data) }),
  getModelAdviceJob: (name: string, id: string) => request<AdviceJob>(advicePath(name, id)),
  cancelModelAdviceJob: (name: string, id: string) =>
    request<AdviceJob>(advicePath(name, id), { method: 'DELETE' }),
  selectAdvisedModel: (name: string, id: string, data: AdviceSelection) =>
    request<JobOut>(advicePath(name, id) + '/select', { method: 'POST', body: JSON.stringify(data) }),
  promoteAdvisedModel: (key: string) =>
    request<AdviceModel>('/custom-models/' + encodeURIComponent(key) + '/promote', { method: 'POST' }),
  retireAdvisedModel: (key: string) =>
    request<AdviceModel>('/custom-models/' + encodeURIComponent(key) + '/retire', { method: 'POST' }),
  // 健康状态
  getHealth: () => request<HealthResponse>('/health'),

  // 数据集
  getDatasets: () => request<DatasetSummary[]>('/datasets'),
  getDatasetDetail: (name: string) => request<DatasetDetail>(`/datasets/${encodeURIComponent(name)}`),
  getDatasetObservations: (name: string) =>
    request<DatasetObservations>(`/datasets/${encodeURIComponent(name)}/observations`),
  getDatasetRecommendation: (name: string) =>
    request<DatasetRecommendation>(`/datasets/${encodeURIComponent(name)}/recommendation`),

  // 数据集上传
  uploadDataset: (formData: FormData) =>
    request<DatasetDetail>('/datasets', {
      method: 'POST',
      body: formData,
    }),

  previewDataset: (formData: FormData) =>
    request<UploadPreview>('/datasets/preview', { method: 'POST', body: formData }),
  getDatasetHealth: (name: string) =>
    request<Insights>(`/datasets/${encodeURIComponent(name)}/health`),

  // 泄漏审计、敏感性曲线、完整报告
  getDatasetAudit: (name: string, p: { n_train: number; n_test: number; tail: number }) =>
    request<Audit>(`/datasets/${encodeURIComponent(name)}/audit?n_train=${p.n_train}&n_test=${p.n_test}&tail=${p.tail}`),
  getSensitivity: (name: string, model: string, mission: number) =>
    request<Sensitivity>(`/datasets/${encodeURIComponent(name)}/sensitivity?model=${model.toLowerCase()}&mission=${mission}`),
  // 不能用普通链接：开发代理会把 Accept 含 text/html 的请求当作页面
  getReport: async (name: string): Promise<Blob> => {
    const response = await fetch(`${API_BASE}/datasets/${encodeURIComponent(name)}/report`, {
      headers: { Accept: 'application/octet-stream' },
    });
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      throw new Error(body?.error?.message ?? `报告生成失败 (${response.status})`);
    }
    return response.blob();
  },

  // 自定义公式模型
  getCustomModels: () => request<CustomModelOut[]>('/custom-models'),
  checkCustomModel: (body: CustomModelIn) =>
    request<AdmissionOut>('/custom-models/check', { method: 'POST', body: JSON.stringify(body) }),
  saveCustomModel: (body: CustomModelIn) =>
    request<CustomModelOut>('/custom-models', { method: 'POST', body: JSON.stringify(body) }),
  deleteCustomModel: (key: string) =>
    request<null>(`/custom-models/${encodeURIComponent(key)}`, { method: 'DELETE' }),

  deleteDataset: (name: string, withExperiments = false) =>
    request<null>(`/datasets/${encodeURIComponent(name)}${withExperiments ? '?with_experiments=true' : ''}`, {
      method: 'DELETE',
    }),

  // 规则解读
  getDatasetInsights: (name: string) =>
    request<Insights>(`/datasets/${encodeURIComponent(name)}/insights`),
  getExperimentInsights: (id: number | string) =>
    request<Insights>(`/experiments/${id}/insights`),

  // 模型注册表
  getModels: () => request<ModelInfo[]>('/models'),

  // 实验
  createExperiment: (spec: ExperimentRequest) =>
    request<ExperimentCreated>('/experiments', {
      method: 'POST',
      body: JSON.stringify(spec),
    }),
  // 后台实验：提交后轮询进度
  createJob: (spec: ExperimentRequest) =>
    request<JobOut>('/experiment-jobs', { method: 'POST', body: JSON.stringify(spec) }),
  getJobs: () => request<JobOut[]>('/experiment-jobs'),
  getJob: (id: string) => request<JobOut>(`/experiment-jobs/${encodeURIComponent(id)}`),
  cancelJob: (id: string) =>
    request<JobOut>(`/experiment-jobs/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  getExperiments: (limit = 20) =>
    request<ExperimentSummary[]>(`/experiments?limit=${limit}`),
  getAssistantStatus: () => request<AssistantStatus>('/assistant/status'),
  askExperimentAssistant: (id: string | number, question: string, options?: Partial<AssistantRequest>) =>
    request<AssistantResponse>('/experiments/' + encodeURIComponent(id) + '/assistant', {
      method: 'POST', body: JSON.stringify({ ...options, question }),
    }),
  getExperimentDetail: (id: number | string) =>
    request<ExperimentDetail>(`/experiments/${id}`),
  getExperimentPredictions: (id: number | string, model?: string) => {
    const q = model ? `?model=${encodeURIComponent(model)}` : '';
    return request<PredictionOut[]>(`/experiments/${id}/predictions${q}`);
  },

  // 第 6 周（W6）：模型对比与预测诊断
  getExperimentComparison: (id: number | string, ensembles = false) =>
    request<Comparison>(`/experiments/${id}/comparison${ensembles ? '?ensembles=true' : ''}`),
  getExperimentPrequential: (id: number | string, reference?: string) => {
    const q = reference ? `?reference=${encodeURIComponent(reference)}` : '';
    return request<Prequential>(`/experiments/${id}/prequential${q}`);
  },
  startSimulationJob: (payload: SimulationRequest) =>
    request<SimulationJob>('/simulation-jobs', { method: 'POST', body: JSON.stringify(payload) }),
  getSimulationJob: (id: string) => request<SimulationJob>('/simulation-jobs/' + encodeURIComponent(id)),
  cancelSimulationJob: (id: string) =>
    request<SimulationJob>('/simulation-jobs/' + encodeURIComponent(id), { method: 'DELETE' }),
  getSolverTrace: (name: string, model: string) =>
    request<SolverTrace>(
      '/datasets/' + encodeURIComponent(name) + '/solver-trace?model=' + encodeURIComponent(model)
    ),
  getGM11Steps: (name: string, nTrain?: number) =>
    request<GM11Steps>(
      '/datasets/' + encodeURIComponent(name) + '/gm11-steps' + (nTrain === undefined ? '' : '?n_train=' + nTrain)
    ),
  getDatasetProfile: (name: string, model = 'go') =>
    request<Profile>(`/datasets/${encodeURIComponent(name)}/profile?model=${encodeURIComponent(model.toLowerCase())}`),

  // 第 6 周（W6）G6.2：可靠性结论卡（H4）
  getDatasetConclusion: (
    name: string,
    params: {
      model: string;
      mission: number;
      target_reliability?: number | null;
      target_intensity?: number | null;
      bootstrap?: number;
      seed?: number;
    }
  ) => {
    const sp = new URLSearchParams();
    sp.set('model', params.model.toLowerCase());
    sp.set('mission', String(params.mission));
    if (params.target_reliability != null) {
      sp.set('target_reliability', String(params.target_reliability));
    }
    if (params.target_intensity != null) {
      sp.set('target_intensity', String(params.target_intensity));
    }
    if (params.bootstrap != null) {
      sp.set('bootstrap', String(params.bootstrap));
    }
    if (params.seed != null) {
      sp.set('seed', String(params.seed));
    }
    return request<Conclusion>(
      `/datasets/${encodeURIComponent(name)}/conclusion?${sp.toString()}`
    );
  },
};
