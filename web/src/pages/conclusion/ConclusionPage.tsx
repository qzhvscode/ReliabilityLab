/**
 * 可靠性发布决策结论卡页面 (ConclusionPage)
 * 路径：/conclusion
 *
 * 科学红线与规范：
 * 1. 所有结论量、置信区间（Delta 方法与 Bootstrap）、达标判断全部来自后端计算，前端绝不自行计算；
 * 2. 模型仅列出经典模型 JM、GO、MO、ISS，首选标记直接取自数据集 recommendation 接口；
 * 3. value 为 null 时显式写“不适用”或“达不到”并展示 note；区间端点为 null 时写“无”，不得用 0 或点估计替代；
 * 4. value === 0 且 note 含“已达标”时高亮“已达标”徽标；bootstrap.reliable === false 时提示失败比例超 20% 警告；
 * 5. 结论卡基于全部观测数据用于发布决策，不参与评测排名。
 */

import { SensitivityChart } from '../../components/common/SensitivityChart';
import { FindingsPanel } from '../../components/common/Findings';
import { Term } from '../../components/common/Term';
import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api, type ApiError } from '../../api/client';
import type {
  Conclusion,
  ConclusionQuantity,
  DatasetRecommendation,
  QuantityInterval,
} from '../../types/api';
import { formatScientific } from '../../utils/format';

const CLASSICAL_MODELS = [
  { key: 'go', label: 'GO (Goel-Okumoto)' },
  { key: 'jm', label: 'JM (Jelinski-Moranda)' },
  { key: 'mo', label: 'MO (Musa-Okumoto)' },
  { key: 'iss', label: 'ISS (Inflection S-Shaped)' },
] as const;

interface SubmittedParams {
  dataset: string;
  models: string[];
  mission: number;
  targetReliability: number | null;
  targetIntensity: number | null;
  bootstrap: number;
  seed: number;
  nonce: number;
}

const formatInterval = (iv: QuantityInterval | null): React.ReactNode => {
  if (!iv) {
    return <span className="null-text">无</span>;
  }
  const lowStr = iv.lower != null ? formatScientific(iv.lower) : '无';
  const highStr = iv.upper != null ? formatScientific(iv.upper) : '无';
  return (
    <span className="font-mono">
      [{iv.lower == null ? <span className="null-text">{lowStr}</span> : lowStr},{' '}
      {iv.upper == null ? <span className="null-text">{highStr}</span> : highStr}]
    </span>
  );
};

const renderConclusionCard = (card: Conclusion, unitFallback: string) => {
  const timeToRel = card.quantities.find((q) => q.key === 'time_to_target_reliability');
  const isRelReached =
    timeToRel != null && timeToRel.value === 0 && (timeToRel.note || '').includes('已达标');
  const displayUnit = timeToRel?.unit || unitFallback;

  return (
    <article
      key={`${card.dataset}-${card.model}`}
      className="parch-card"
      data-testid={`conclusion-card-${card.model.toLowerCase()}`}
      style={{
        borderTop: '4px solid var(--rubric)',
        display: 'flex',
        flexDirection: 'column',
        gap: '18px',
      }}
    >
      {/* 1. 结论卡标题头 */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: '10px',
          borderBottom: '1px solid var(--rule)',
          paddingBottom: '12px',
        }}
      >
        <div>
          <div style={{ fontSize: '12px', color: 'var(--ink-soft)' }}>H4 软件发布决策结论卡</div>
          <h3 style={{ margin: '2px 0 0', fontSize: '20px', color: 'var(--ink)' }}>
            {card.dataset} · <span className="font-mono">{card.model.toUpperCase()}</span>
          </h3>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
          <span
            className={`badge ${
              card.status.toUpperCase() === 'OK' ? 'badge-olive' : 'badge-rubric'
            }`}
          >
            拟合状态: {card.status.toUpperCase()}
          </span>
          <span className="badge">n = {card.n}</span>
          <span className="badge font-mono">
            T = {formatScientific(card.end_time)} {displayUnit}
          </span>
          <span className="badge">{card.censored ? '右删失 (是)' : '失效截尾 (否)'}</span>
        </div>
      </div>

      {/* 2. 重点突出一行：达到 R* 还需测试 τ */}
      {timeToRel && (
        <div
          className="decree-card"
          data-testid={`highlight-tau-${card.model.toLowerCase()}`}
          style={{
            margin: 0,
            padding: '16px 20px',
            background: isRelReached ? 'var(--wash-olive)' : 'var(--parch-hi)',
            borderColor: isRelReached ? 'var(--olive)' : 'var(--rubric)',
          }}
        >
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: '10px',
            }}
          >
            <div style={{ fontSize: '18px', fontWeight: 700, color: 'var(--ink)' }}>
              {isRelReached ? (
                <>
                  达到 R* = {card.target_reliability ?? '—'} ：
                  <span style={{ color: 'var(--olive)' }}>当前已达标 (τ = 0)</span>
                </>
              ) : timeToRel.value == null ? (
                <>
                  达到 R* = {card.target_reliability ?? '—'} 还需测试：
                  <span style={{ color: 'var(--rubric)' }}>达不到 / 不适用</span>
                </>
              ) : (
                <>
                  达到 R* = {card.target_reliability ?? '—'} 还需测试 τ ={' '}
                  <span className="font-mono" style={{ color: 'var(--rubric)', fontSize: '22px' }}>
                    {formatScientific(timeToRel.value)}
                  </span>{' '}
                  <span style={{ fontSize: '14px', fontWeight: 400 }}>{timeToRel.unit}</span>
                </>
              )}
            </div>

            {isRelReached && (
              <span className="badge badge-olive" data-testid="highlight-badge-reached">
                已达标
              </span>
            )}
          </div>

          <div
            style={{
              marginTop: '8px',
              display: 'flex',
              gap: '20px',
              flexWrap: 'wrap',
              fontSize: '13px',
              color: 'var(--ink-soft)',
            }}
          >
            <span>Delta 95% 区间：{formatInterval(timeToRel.delta)}</span>
            <span>Bootstrap 95% 区间：{formatInterval(timeToRel.bootstrap)}</span>
            {timeToRel.note && <span>说明：{timeToRel.note}</span>}
          </div>
        </div>
      )}

      {/* 3. bootstrap 不可靠警示条（K3） */}
      {!card.bootstrap.reliable && (
        <div
          className="pitfall"
          role="alert"
          data-testid="bootstrap-unreliable-alert"
          style={{ margin: 0 }}
        >
          <div className="pitfall-title">bootstrap 失败比例超过 20%，区间不可靠</div>
          <div style={{ fontSize: '13px' }}>
            在 {card.bootstrap.b} 组参数 bootstrap 中有 {card.bootstrap.failed} 组拟合失败，区间不可靠。
          </div>
        </div>
      )}

      {/* 4. 全量结论指标三线表 */}
      <div className="table-wrap">
        <table className="academic-table" data-testid={`conclusion-table-${card.model.toLowerCase()}`}>
          <thead>
            <tr>
              <th>结论指标</th>
              <th className="text-right">点估计</th>
              <th>Delta 方法 95% 区间<Term k="delta" /></th>
              <th>Bootstrap 95% 区间<Term k="bootstrap" /></th>
              <th>备注与判定说明</th>
            </tr>
          </thead>
          <tbody>
            {card.quantities.map((q: ConclusionQuantity) => {
              const qReached = q.value === 0 && (q.note || '').includes('已达标');
              const isUnreachable = q.value == null && (q.note || '').includes('达不到');
              return (
                <tr key={q.key} data-testid={`quantity-row-${q.key}`}>
                  <td style={{ fontWeight: 600 }}>{q.label}</td>
                  <td className="text-right font-mono">
                    {q.value == null ? (
                      <span className="null-text">{isUnreachable ? '达不到' : '不适用'}</span>
                    ) : (
                      <span>
                        {formatScientific(q.value)} {q.unit}
                        {qReached && (
                          <span
                            className="badge badge-olive"
                            data-testid={`reached-badge-${q.key}`}
                            style={{ marginLeft: '6px' }}
                          >
                            已达标
                          </span>
                        )}
                      </span>
                    )}
                  </td>
                  <td>{formatInterval(q.delta)}</td>
                  <td>{formatInterval(q.bootstrap)}</td>
                  <td style={{ fontSize: '12.5px', color: 'var(--ink-soft)' }}>{q.note || '—'}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* 5. Bootstrap 执行元数据 */}
      <div
        style={{
          display: 'flex',
          gap: '18px',
          flexWrap: 'wrap',
          fontSize: '12.5px',
          color: 'var(--ink-soft)',
          background: 'rgba(181, 160, 122, 0.12)',
          padding: '8px 12px',
          borderRadius: '4px',
        }}
      >
        <span>
          Bootstrap 次数 B = <b className="font-mono">{card.bootstrap.b}</b>
        </span>
        <span>
          失败样本数 = <b className="font-mono">{card.bootstrap.failed}</b>
        </span>
        <span>
          随机种子 = <b className="font-mono">{card.bootstrap.seed}</b>
        </span>
        <span>
          求解耗时 = <b className="font-mono">{formatScientific(card.bootstrap.elapsed_s)}s</b>
        </span>
        <span>
          任务时长 Δ = <b className="font-mono">{formatScientific(card.mission)}</b>
        </span>
      </div>

      {/* 6. 前提假设、告警与固定声明 */}
      <div style={{ fontSize: '13px', display: 'flex', flexDirection: 'column', gap: '8px' }}>
        <FindingsPanel findings={card.findings} title="发布决策解读" />
        <SensitivityChart dataset={card.dataset} model={card.model} mission={card.mission} />

        {card.assumptions && card.assumptions.length > 0 && (
          <div>
            <b style={{ color: 'var(--ink)' }}>模型前提假设：</b>
            <ul style={{ margin: '4px 0 0 18px', padding: 0, color: 'var(--ink-soft)' }}>
              {card.assumptions.map((a, idx) => (
                <li key={idx}>{a}</li>
              ))}
            </ul>
          </div>
        )}

        {card.warnings && card.warnings.length > 0 && (
          <div>
            <b style={{ color: 'var(--rubric)' }}>审计警示：</b>
            <ul style={{ margin: '4px 0 0 18px', padding: 0, color: 'var(--rubric)' }}>
              {card.warnings.map((w, idx) => (
                <li key={idx}>{w}</li>
              ))}
            </ul>
          </div>
        )}

        <div
          style={{
            marginTop: '4px',
            paddingTop: '8px',
            borderTop: '1px dashed var(--rule)',
            color: 'var(--ink-soft)',
            fontStyle: 'italic',
          }}
        >
          ★ 结论在模型假设成立时才有意义；结论卡基于全部观测数据，不参与评测排名。
        </div>
      </div>
    </article>
  );
};

export const ConclusionPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const initialDataset = searchParams.get('dataset') || 'sys1';
  const initialUrlModel = searchParams.get('model');

  // 表单输入状态
  const [dataset, setDataset] = useState<string>(initialDataset);
  const [selectedModels, setSelectedModels] = useState<string[]>(() =>
    initialUrlModel ? [initialUrlModel.toLowerCase()] : ['go']
  );
  const [missionInput, setMissionInput] = useState<string>('500');
  const [targetRelInput, setTargetRelInput] = useState<string>('0.9');
  const [targetIntInput, setTargetIntInput] = useState<string>('');
  const [bootstrapInput, setBootstrapInput] = useState<string>('200');
  const [seedInput, setSeedInput] = useState<string>('0');
  const [validationError, setValidationError] = useState<string | null>(null);

  // 已提交用于查询的参数
  const [submitted, setSubmitted] = useState<SubmittedParams | null>(() => {
    // 若 URL 显式传了 model（如测试 K4 /conclusion?dataset=sys1&model=bp），首次直接发起请求
    if (initialUrlModel) {
      return {
        dataset: initialDataset,
        models: [initialUrlModel.toLowerCase()],
        mission: 500,
        targetReliability: 0.9,
        targetIntensity: null,
        bootstrap: 200,
        seed: 0,
        nonce: 0,
      };
    }
    return {
      dataset: initialDataset,
      models: ['go'],
      mission: 500,
      targetReliability: 0.9,
      targetIntensity: null,
      bootstrap: 200,
      seed: 0,
      nonce: 0,
    };
  });

  // 1. 数据集列表
  const { data: datasets } = useQuery({
    queryKey: ['datasets-list-conclusion'],
    queryFn: api.getDatasets,
  });

  // 2. 当前数据集详情（获取单位与中位数作为默认 Δ 提示）
  const { data: datasetDetail } = useQuery({
    queryKey: ['dataset-detail-conclusion', dataset],
    queryFn: () => api.getDatasetDetail(dataset),
    enabled: !!dataset,
  });

  // 3. 当前数据集推荐面板（读取推荐首选标记，不在前端自判）
  const { data: recommendation } = useQuery<DatasetRecommendation>({
    queryKey: ['dataset-recommendation-conclusion', dataset],
    queryFn: () => api.getDatasetRecommendation(dataset),
    enabled: !!dataset,
    retry: false,
  });

  // 切换数据集且尚无用户手工覆盖时，同步中位间隔作为推荐默认任务时长 Δ
  useEffect(() => {
    if (datasetDetail?.median != null && datasetDetail.median > 0 && !initialUrlModel) {
      const rounded = Number(datasetDetail.median.toPrecision(3));
      setMissionInput(String(rounded));
    }
  }, [datasetDetail?.name, datasetDetail?.median, initialUrlModel]);

  const primaryRecommendedModels = new Set(
    (recommendation?.recommended || [])
      .filter((r) => r.role === 'primary')
      .map((r) => r.model.toLowerCase())
  );

  // 4. 请求结论卡数据（支持多模型并排对比）
  const {
    data: conclusions,
    isFetching,
    error: apiError,
  } = useQuery<Conclusion[]>({
    queryKey: ['dataset-conclusions', submitted],
    queryFn: async () => {
      if (!submitted || submitted.models.length === 0) return [];
      const results = await Promise.all(
        submitted.models.map((m) =>
          api.getDatasetConclusion(submitted.dataset, {
            model: m,
            mission: submitted.mission,
            target_reliability: submitted.targetReliability,
            target_intensity: submitted.targetIntensity,
            bootstrap: submitted.bootstrap,
            seed: submitted.seed,
          })
        )
      );
      return results;
    },
    enabled: !!submitted && submitted.models.length > 0,
    retry: false,
  });

  const toggleModel = (modelKey: string) => {
    setSelectedModels((prev) => {
      if (prev.includes(modelKey)) {
        return prev.length > 1 ? prev.filter((m) => m !== modelKey) : prev;
      }
      return [...prev, modelKey];
    });
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setValidationError(null);

    if (selectedModels.length === 0) {
      setValidationError('请至少选择一个经典可靠性模型（JM、GO、MO 或 ISS）');
      return;
    }

    const missionVal = Number(missionInput);
    if (!Number.isFinite(missionVal) || missionVal <= 0) {
      setValidationError('任务时长 Δ 必须为大于 0 的数值');
      return;
    }

    let targetRelVal: number | null = null;
    if (targetRelInput.trim() !== '') {
      targetRelVal = Number(targetRelInput);
      if (!Number.isFinite(targetRelVal) || targetRelVal <= 0 || targetRelVal >= 1) {
        setValidationError('目标可靠度 R* 必须在开区间 (0, 1) 内');
        return;
      }
    }

    let targetIntVal: number | null = null;
    if (targetIntInput.trim() !== '') {
      targetIntVal = Number(targetIntInput);
      if (!Number.isFinite(targetIntVal) || targetIntVal <= 0) {
        setValidationError('目标失效强度 λ* 必须为大于 0 的正数');
        return;
      }
    }

    const bootstrapVal = Number(bootstrapInput);
    if (!Number.isInteger(bootstrapVal) || bootstrapVal < 1 || bootstrapVal > 1000) {
      setValidationError('Bootstrap 重抽样次数 B 须为 1 至 1000 之间的整数（上限 1000）');
      return;
    }

    const seedVal = Number(seedInput);
    if (!Number.isInteger(seedVal)) {
      setValidationError('随机种子 seed 须为整数');
      return;
    }

    setSubmitted((prev) => ({
      dataset,
      models: selectedModels,
      mission: missionVal,
      targetReliability: targetRelVal,
      targetIntensity: targetIntVal,
      bootstrap: bootstrapVal,
      seed: seedVal,
      nonce: (prev?.nonce ?? 0) + 1,
    }));
  };

  const errObj = apiError as ApiError | undefined;
  const datasetUnit = datasetDetail?.unit || '';

  return (
    <div className="conclusion-page">
      {/* 头部导航与标题 */}
      <header className="page-header">
        <div className="page-kicker">H4 发布决策支持 · 剩余缺陷、失效强度与达标测试时长评估</div>
        <div className="page-title">
          <span>可靠性结论卡（发布决策视图）</span>
          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
            <Link to={`/datasets/${encodeURIComponent(dataset)}`} className="btn btn-sm">
              查看 {dataset} 数据详情 →
            </Link>
          <button type="button" className="btn btn-sm" onClick={() => window.print()}>打印 / 导出 PDF</button>
          </div>
        </div>
        <div className="ornament">
          <span />
        </div>
      </header>

      {/* 输入参数区 */}
      <section className="parch-card" style={{ marginBottom: '28px' }}>
        <form onSubmit={handleSubmit} noValidate>
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
              gap: '16px',
              marginBottom: '18px',
            }}
          >
            {/* 数据集选择 */}
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label className="form-label" htmlFor="conclusion-dataset">
                目标数据集
              </label>
              <select
                id="conclusion-dataset"
                className="form-select font-mono"
                value={dataset}
                onChange={(e) => {
                  setDataset(e.target.value);
                  setValidationError(null);
                }}
              >
                {datasets && datasets.length > 0 ? (
                  datasets.map((d) => (
                    <option key={d.name} value={d.name}>
                      {d.name} ({d.n_failures} 次, {d.unit})
                    </option>
                  ))
                ) : (
                  <option value={dataset}>{dataset}</option>
                )}
              </select>
            </div>

            {/* 任务时长 Δ */}
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label className="form-label" htmlFor="conclusion-mission">
                任务时长 Δ {datasetUnit ? `(${datasetUnit})` : ''}
              </label>
              <input
                id="conclusion-mission"
                type="number"
                step="any"
                className="form-input font-mono"
                value={missionInput}
                onChange={(e) => setMissionInput(e.target.value)}
                data-testid="input-mission"
              />
              {datasetDetail?.median != null && datasetDetail.median > 0 && (
                <div
                  style={{ fontSize: '11.5px', color: 'var(--ink-soft)', marginTop: '4px' }}
                  data-testid="mission-median-hint"
                >
                  该数据集的中位间隔为 {formatScientific(datasetDetail.median)}，可作参考
                </div>
              )}
            </div>

            {/* 目标可靠度 R* */}
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label className="form-label" htmlFor="conclusion-target-rel">
                目标可靠度 R*（0–1 之间）
              </label>
              <input
                id="conclusion-target-rel"
                type="number"
                step="0.01"
                className="form-input font-mono"
                value={targetRelInput}
                onChange={(e) => setTargetRelInput(e.target.value)}
                data-testid="input-target-reliability"
              />
            </div>

            {/* 可选目标失效强度 λ* */}
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label className="form-label" htmlFor="conclusion-target-int">
                可选目标强度 λ* {datasetUnit ? `(次/${datasetUnit})` : ''}
              </label>
              <input
                id="conclusion-target-int"
                type="number"
                step="any"
                placeholder="可选（留空不计算）"
                className="form-input font-mono"
                value={targetIntInput}
                onChange={(e) => setTargetIntInput(e.target.value)}
                data-testid="input-target-intensity"
              />
            </div>

            {/* Bootstrap 次数 B */}
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label className="form-label" htmlFor="conclusion-bootstrap">
                Bootstrap 次数 B（上限 1000）
              </label>
              <input
                id="conclusion-bootstrap"
                type="number"
                className="form-input font-mono"
                value={bootstrapInput}
                onChange={(e) => setBootstrapInput(e.target.value)}
                data-testid="input-bootstrap"
              />
            </div>

            {/* 随机种子 seed */}
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label className="form-label" htmlFor="conclusion-seed">
                随机种子 (seed)
              </label>
              <input
                id="conclusion-seed"
                type="number"
                className="form-input font-mono"
                value={seedInput}
                onChange={(e) => setSeedInput(e.target.value)}
                data-testid="input-seed"
              />
            </div>
          </div>

          {/* 经典模型选择区（支持多选并排对比，仅列出 JM/GO/MO/ISS） */}
          <div style={{ marginBottom: '18px' }}>
            <div className="form-label" style={{ marginBottom: '8px' }}>
              经典模型选择（仅支持 JM / GO / MO / ISS，支持多选并排对比）：
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '10px' }}>
              {CLASSICAL_MODELS.map((m) => {
                const checked = selectedModels.includes(m.key);
                const isPrimaryRecommended = primaryRecommendedModels.has(m.key);
                return (
                  <label
                    key={m.key}
                    data-testid={`model-option-${m.key}`}
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: '8px',
                      padding: '8px 12px',
                      border: `1px solid ${checked ? 'var(--rubric)' : 'var(--rule)'}`,
                      background: checked ? 'var(--wash)' : 'var(--parch-hi)',
                      borderRadius: '4px',
                      cursor: 'pointer',
                      fontSize: '13.5px',
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleModel(m.key)}
                    />
                    <span className="font-mono" style={{ fontWeight: 700 }}>
                      {m.label}
                    </span>
                    {isPrimaryRecommended && (
                      <span className="badge badge-olive" data-testid={`primary-badge-${m.key}`}>
                        ★ 推荐首选
                      </span>
                    )}
                  </label>
                );
              })}
            </div>
          </div>

          {/* 前端输入校验警示 */}
          {validationError && (
            <div
              className="pitfall"
              role="alert"
              data-testid="conclusion-validation-error"
              style={{ marginBottom: '14px' }}
            >
              <div className="pitfall-title">输入参数校验未通过</div>
              <div>{validationError}</div>
            </div>
          )}

          {/* 提交按钮 */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '14px', flexWrap: 'wrap' }}>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={isFetching}
              data-testid="submit-conclusion-btn"
            >
              {isFetching ? '正在求解结论卡及 Bootstrap 区间...' : '生成可靠性结论卡'}
            </button>

            {isFetching && (
              <span style={{ fontSize: '13px', color: 'var(--ink-soft)' }}>
                Bootstrap 重抽样次数较多时可能耗时数秒，请勿重复提交...
              </span>
            )}
          </div>
        </form>
      </section>

      {/* 后端接口报错（K4） */}
      {apiError && (
        <div
          className="pitfall"
          role="alert"
          data-testid="conclusion-api-error"
          style={{ marginBottom: '24px' }}
        >
          <div className="pitfall-title">结论卡计算失败（{errObj?.status || '请求异常'}）</div>
          <div>{errObj?.message || '无法生成可靠性结论卡'}</div>
        </div>
      )}

      {/* 结论卡展示区（支持多卡并排对比） */}
      {conclusions && conclusions.length > 0 && (
        <section
          style={{
            display: 'grid',
            gridTemplateColumns:
              conclusions.length > 1 ? 'repeat(auto-fit, minmax(520px, 1fr))' : '1fr',
            gap: '22px',
          }}
          data-testid="conclusion-cards-container"
        >
          {conclusions.map((card) => renderConclusionCard(card, datasetUnit))}
        </section>
      )}
    </div>
  );
};
