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

// ==================== 第 6 周（W6）对比、诊断与结论卡契约类型（权威来源于 OpenAPI） ====================

// 对比页 (Comparison)
export type Comparison = components['schemas']['Comparison'];
export type ComparisonScope = components['schemas']['ComparisonScope'];
export type ComparisonScopeModel = components['schemas']['ComparisonScore'];
export type ComparisonCumulativeAbsError = components['schemas']['CumulativeAbsError'];
export type ComparisonExcluded = components['schemas']['ExcludedModel'];
export type ResidualTestRow = components['schemas']['ResidualTestOut'];

// 诊断页 - 预测质量 (Prequential)
export type Prequential = components['schemas']['Prequential'];
export type PrequentialModel = components['schemas']['PrequentialModel'];
export type PrequentialUPlot = components['schemas']['UPlot'];
export type PrequentialYPlot = components['schemas']['YPlot'];
export type PlrCurve = components['schemas']['PlrCurve'];
export type PlrMatrixEntry = components['schemas']['PlrFinal'];

// 诊断页 - 似然曲面与剖面区间 (Profile)
export type Profile = components['schemas']['Profile'];
export type ProfileParameter = components['schemas']['ProfileParameter'];
export type ProfileSurface = components['schemas']['Surface'];

// 结论卡页 (Conclusion)
export type QuantityInterval = components['schemas']['QuantityInterval'];
export type ConclusionQuantity = components['schemas']['ConclusionQuantity'];
export type BootstrapInfo = components['schemas']['BootstrapInfo'];
export type Conclusion = components['schemas']['Conclusion'];

// 泄漏审计与敏感性曲线
export type Audit = components['schemas']['Audit'];
export type Sensitivity = components['schemas']['Sensitivity'];

// 自定义模型
export type AdmissionOut = components['schemas']['AdmissionOut'];
export type CustomModelIn = components['schemas']['CustomModelIn'];
export type CustomModelOut = components['schemas']['CustomModelOut'];

// 后台实验与上传预览
export type JobOut = components['schemas']['JobOut'];
export type UploadPreview = components['schemas']['UploadPreview'];

// 规则解读
export type FindingOut = components['schemas']['FindingOut'];
export type Insights = components['schemas']['Insights'];

export type SolverTrace = components['schemas']['SolverTrace'];
export type GM11Steps = components['schemas']['GM11Steps'];
export type SurveySnapshot = components['schemas']['SurveySnapshot'];
export type SimulationJob = components['schemas']['SimulationJob'];
export type SimulationRequest = components['schemas']['SimulationRequest'];
export type SimulationCoverage = components['schemas']['SimulationCoverage'];

export type AssistantRequest = components['schemas']['AssistantRequest'];
export type AssistantResponse = components['schemas']['AssistantResponse'];
export type AssistantStatus = components['schemas']['AssistantStatus'];
