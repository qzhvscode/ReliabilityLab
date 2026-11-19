/**
 * 软件可靠性分析平台 API 类型定义
 * 直接从 openapi.generated.ts 导出权威规范类型，保留向后兼容语义别名
 * 补充第 6 周（W6）新约定的扩展类型（待 T6.2 合并后通过 openapi-typescript 刷新）
 */

import type { components } from './api.generated';

// 基础与系统监控
export type HealthResponse = components['schemas']['HealthResponse'];
export type ErrorDetail = components['schemas']['ErrorDetail'];
export type ErrorResponse = components['schemas']['ErrorResponse'];
export type ErrorCode = ErrorDetail['code'];

// 数据集相关类型（权威来源于 OpenAPI）
export type DatasetSummary = components['schemas']['DatasetSummary'];
export type DatasetDetail = components['schemas']['DatasetDetail'];
export type TrendInfo = components['schemas']['TrendInfo'];
export type LaplacePoint = components['schemas']['LaplacePoint'];

// 观测值及序列
export type EventObservation = components['schemas']['EventObservation'];
export type ObservationEvent = EventObservation;

export type GroupObservation = components['schemas']['GroupObservation'];
export type ObservationGroup = GroupObservation;

export type Observations = components['schemas']['Observations'];
export type DatasetObservations = Observations;

// 模型推荐面板
export type Recommendation = components['schemas']['Recommendation'];
export type DatasetRecommendation = Recommendation;

export type RecommendedModel = components['schemas']['RecommendedModel'];
export type ModelRecommendationItem = RecommendedModel;

export type RejectedModel = components['schemas']['RejectedModel'];
export type NotRecommendedItem = RejectedModel;

export type RecommendationEvidence = components['schemas']['RecommendationEvidence'];

export type AicRow = components['schemas']['AicRow'];
export type RecommendationAicItem = AicRow;

export type MeanTest = components['schemas']['MeanTest'];

// 模型与实验运行相关
export type ModelInfo = components['schemas']['ModelInfo'];
export type ExperimentSummary = components['schemas']['ExperimentSummary'];
export type ExperimentCreated = components['schemas']['ExperimentCreated'];
export type ExperimentRequest = components['schemas']['ExperimentRequest'];
export type ExperimentDetail = components['schemas']['ExperimentDetail'];
export type RunDetail = components['schemas']['RunDetail'];
export type Curve = components['schemas']['Curve'];
export type CurveData = Curve;
export type MetricValue = components['schemas']['MetricValue'];
export type PredictionOut = components['schemas']['PredictionOut'];

// ==================== 第 6 周（W6）G6.1 对比与诊断契约类型 ====================

// 对比页 (Comparison)
export interface ComparisonScopeModel {
  model: string;
  rank: number | null;
  n_used: number;
  metrics: {
    mae?: number | null;
    ae?: number | null;
    mspe?: number | null;
    rmse?: number | null;
    r2?: number | null;
  };
  reason?: string | null;
}

export interface ComparisonCumulativeAbsError {
  model: string;
  values: (number | null)[];
}

export interface ComparisonScope {
  indices: number[];
  models: ComparisonScopeModel[];
  cumulative_abs_error: ComparisonCumulativeAbsError[];
}

export interface ComparisonExcluded {
  model: string;
  coverage: number | null;
  reason: string;
}

export interface ResidualTestRow {
  model: string;
  n: number;
  mean: number | null;
  std: number | null;
  skewness: number | null;
  ljung_box_p: number | null;
  ljung_box_lag: number | null;
  runs_z: number | null;
  note: string | null;
}

export interface Comparison {
  experiment_id: number;
  mode: string;
  scopes: {
    all: ComparisonScope;
    common: ComparisonScope;
    comparable: ComparisonScope;
    [key: string]: ComparisonScope;
  };
  excluded: ComparisonExcluded[];
  residual_tests: ResidualTestRow[];
}

// 诊断页 - 预测质量 (Prequential)
export interface PrequentialUPlot {
  n: number;
  d: number;
  p_value: number;
  direction: 'optimistic' | 'pessimistic' | string;
  points: [number, number][]; // [u, F]
}

export interface PrequentialYPlot {
  n: number;
  d: number;
  p_value: number;
  points: [number, number][]; // [i/m, y]
}

export interface PrequentialModel {
  model: string;
  n: number;
  log_likelihood: number | null;
  log_lik_steps: number;
  u_plot: PrequentialUPlot | null;
  y_plot: PrequentialYPlot | null;
  note: string | null;
}

export interface PlrCurve {
  model: string;
  steps: number[];
  values: number[];
}

export interface PlrMatrixEntry {
  first: string;
  second: string;
  final: number;
}

export interface Prequential {
  experiment_id: number;
  common_steps: number;
  models: PrequentialModel[];
  plr: {
    reference: string;
    curves: PlrCurve[];
  };
  plr_matrix: PlrMatrixEntry[];
}

// 诊断页 - 似然曲面与剖面区间 (Profile)
export interface ProfileParameter {
  parameter: string;
  mle: number | null;
  threshold: number;
  interval: {
    lower: number | null;
    upper: number | null;
    note: string | null;
  };
  wald: {
    lower: number | null;
    upper: number | null;
  };
  curve: {
    values: number[];
    loglik: number[];
  };
  notes: string[];
}

export interface ProfileSurface {
  a_values: number[];
  b_values: number[];
  delta: number[][];
  ridge: [number, number][]; // [b, a]
  mle: [number, number] | null; // [a, b]
}

export interface Profile {
  dataset: string;
  model: string;
  n: number;
  parameters: ProfileParameter[];
  surface: ProfileSurface | null;
  surface_note: string | null;
}
