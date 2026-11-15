/**
 * 软件可靠性分析平台 API 类型定义
 * 基于 openapi.generated.ts 并补充第 5 周（W5）新约定的扩展字段
 */

import type { components } from './api.generated';

export type RawDatasetSummary = components['schemas']['DatasetSummary'];
export type RawDatasetDetail = components['schemas']['DatasetDetail'];
export type TrendInfo = components['schemas']['TrendInfo'];
export type LaplacePoint = components['schemas']['LaplacePoint'];
export type HealthResponse = components['schemas']['HealthResponse'];
export type ModelInfo = components['schemas']['ModelInfo'];
export type ExperimentSummary = components['schemas']['ExperimentSummary'];
export type ExperimentCreated = components['schemas']['ExperimentCreated'];
export type ExperimentRequest = components['schemas']['ExperimentRequest'];
export type MetricValue = components['schemas']['MetricValue'];
export type PredictionOut = components['schemas']['PredictionOut'];

export type DatasetSummary = RawDatasetSummary & {
  source?: 'builtin' | 'upload';
};

export type DatasetDetail = RawDatasetDetail & {
  source?: 'builtin' | 'upload';
};

export interface CurveData {
  t: number[];
  m: number[];
}

export type RunDetail = components['schemas']['RunDetail'] & {
  curve?: CurveData | null;
  curve_note?: string | null;
};

export type ExperimentDetail = Omit<components['schemas']['ExperimentDetail'], 'runs'> & {
  runs: RunDetail[];
};

export interface ObservationEvent {
  index: number;
  time: number;
  interval: number;
}

export interface ObservationGroup {
  index: number;
  t_start: number;
  t_end: number;
  count: number;
}

export interface DatasetObservations {
  dataset: string;
  data_kind: 'interfailure_times' | 'failure_times' | 'grouped_counts' | string;
  unit: string;
  end_time: number | null;
  events: ObservationEvent[] | null;
  groups: ObservationGroup[] | null;
}

export interface ModelRecommendationItem {
  model: string;
  role: 'primary' | 'secondary';
  reasons: string[];
}

export interface NotRecommendedItem {
  model: string;
  reasons: string[];
}

export interface RecommendationEvidence {
  step: number;
  title: string;
  finding: string;
  conclusion: string;
}

export interface RecommendationAicItem {
  model: string;
  status: string;
  aic: number | null;
  log_lik: number | null;
}

export interface DatasetRecommendation {
  dataset: string;
  scope: 'full_data' | 'training_segment' | string;
  n_used: number;
  trend: TrendInfo;
  mean_test: {
    direction: 'increasing' | 'decreasing' | 'flat' | 'undefined';
    relative_change: number | null;
    consistent: boolean | null;
    note: string;
  };
  confidence: 'high' | 'medium' | 'low' | 'none';
  recommended: ModelRecommendationItem[];
  not_recommended: NotRecommendedItem[];
  evidence: RecommendationEvidence[];
  aic: RecommendationAicItem[];
}
