/**
 * 软件可靠性分析平台 API 类型定义
 * 直接从 openapi.generated.ts 导出权威规范类型，保留向后兼容语义别名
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

// ==================== 第 6 周（W6）G6.2 结论卡契约类型 ====================
// 待 T6.2 合并后通过 npm run gen:api 刷新 api.generated.ts

export interface QuantityInterval {
  lower: number | null;
  upper: number | null;
}

export interface ConclusionQuantity {
  key: string;
  label: string;
  unit: string;
  value: number | null;
  delta: QuantityInterval | null;
  bootstrap: QuantityInterval | null;
  note: string;
}

export interface BootstrapInfo {
  b: number;
  failed: number;
  seed: number;
  reliable: boolean;
  elapsed_s: number;
}

export interface Conclusion {
  dataset: string;
  model: string;
  status: string;
  n: number;
  end_time: number;
  censored: boolean;
  mission: number;
  target_reliability: number | null;
  target_intensity: number | null;
  quantities: ConclusionQuantity[];
  bootstrap: BootstrapInfo;
  assumptions: string[];
  warnings: string[];
}
