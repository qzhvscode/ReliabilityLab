/**
 * 开篇三问：可靠性在增长吗 / 用哪个模型 / 能发布吗、还要测多久。
 * 本页只编排后端给出的解读，不做任何计算或判断。
 */

import React, { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import { InsightsBlock } from '../../components/common/InsightsBlock';
import { FindingsPanel } from '../../components/common/Findings';

const CARD_MODELS = ['GO', 'JM', 'MO', 'ISS'];

const Question: React.FC<{ n: string; title: string; children: React.ReactNode }> = ({ n, title, children }) => (
  <section style={{ marginBottom: 36 }}>
    <h3 className="section-title"><span className="n">{n}</span> {title}</h3>
    {children}
  </section>
);

const ModelRelease: React.FC<{ name: string; model: string; mission: number; target: number }> = ({ name, model, mission, target }) => {
  const card = useQuery({
    queryKey: ['question-conclusion', name, model, mission, target],
    queryFn: () => api.getDatasetConclusion(name, { model, mission, target_reliability: target, bootstrap: 200, seed: 0 }),
  });
  if (card.isLoading) return <div>正在计算 {model} 结论卡...</div>;
  if (card.error) return <div className="pitfall" role="alert">{model}：{(card.error as Error).message}</div>;
  if (!card.data) return null;
  return <FindingsPanel findings={card.data.findings} title={`${card.data.model} 结论卡（任务时长取中位间隔，R* = ${card.data.target_reliability ?? '—'}）`} />;
};

export const QuestionsPage: React.FC = () => {
  const [params, setParams] = useSearchParams();
  const name = params.get('dataset') || 'sys1';
  const [target, setTarget] = useState('0.9');
  const datasets = useQuery({ queryKey: ['datasets'], queryFn: api.getDatasets });
  const detail = useQuery({ queryKey: ['dataset', name], queryFn: () => api.getDatasetDetail(name) });
  const advice = useQuery({ queryKey: ['recommendation', name], queryFn: () => api.getDatasetRecommendation(name) });
  const experiments = useQuery({ queryKey: ['experiments', 100], queryFn: () => api.getExperiments(100) });

  const latest = experiments.data?.find((e) => e.dataset === name && e.mode === 'rolling');
  const primaries = (advice.data?.recommended ?? [])
    .filter((m) => m.role === 'primary' && CARD_MODELS.includes(m.model.toUpperCase()))
    .map((m) => m.model.toUpperCase());
  const mission = detail.data?.median ?? null;
  const rel = Number(target);
  const validTarget = rel > 0 && rel < 1;
  const grouped = detail.data?.data_kind === 'grouped_counts';
  const ready = mission != null && mission > 0 && validTarget && !grouped;

  return (
    <div>
      <div className="page-header">
        <div className="page-kicker">课件开篇三问</div>
        <h1 className="page-title">从数据到发布决策</h1>
      </div>
      <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap', margin: '18px 0 26px' }}>
        <label className="form-label">
          数据集{' '}
          <select className="form-control" aria-label="选择数据集" value={name} onChange={(e) => setParams({ dataset: e.target.value })}>
            {(datasets.data ?? [{ name }]).map((d) => <option key={d.name} value={d.name}>{d.name}</option>)}
          </select>
        </label>
        <label className="form-label">
          目标可靠度 R*{' '}
          <input className="form-control" aria-label="目标可靠度" value={target} onChange={(e) => setTarget(e.target.value)} />
        </label>
      </div>

      <Question n="壹" title="可靠性在增长吗？">
        <InsightsBlock kind="dataset" id={name} topics={['trend', 'data']} title="趋势与数据条件" />
        <Link to={`/datasets/${encodeURIComponent(name)}`}>查看趋势检验图与推理链 →</Link>
      </Question>

      <Question n="贰" title="该用哪个模型，预测可信吗？">
        <InsightsBlock kind="dataset" id={name} topics={['selection']} title="推荐与拟合（全部数据，探索性）" />
        {latest ? (
          <>
            <InsightsBlock kind="experiment" id={String(latest.id)} title={`滚动评测实验 #${latest.id}`} />
            <Link to={`/experiments/${latest.id}/compare`}>查看对比 →</Link>
          </>
        ) : experiments.isLoading ? null : (
          <div className="info-callout">该数据集还没有滚动评测实验。<Link to="/modeling">前往建模页新建 →</Link></div>
        )}
      </Question>

      <Question n="叁" title="能发布吗，还要测多久？">
        {grouped && <div className="info-callout">分组数据没有失效时刻，不支持结论卡。</div>}
        {!grouped && advice.data && primaries.length === 0 && <div className="info-callout">首选中没有支持结论卡的模型（JM、GO、MO、ISS）。</div>}
        {!validTarget && <div className="pitfall" role="alert">目标可靠度须在 (0, 1) 内</div>}
        {!grouped && primaries.length > 0 && detail.data && !(mission && mission > 0) && <div className="info-callout">中位间隔不为正，请到结论页自行填写任务时长。</div>}
        {ready && primaries.length > 1 && (
          <div className="info-callout">各模型的结论可能不同，请结合第贰问的预测质量一起看，不要只取最乐观的一个。</div>
        )}
        {ready && primaries.map((model) => (
          <ModelRelease key={model} name={name} model={model} mission={mission!} target={rel} />
        ))}
        {ready && primaries.length > 0 && (
          <Link to={`/conclusion?dataset=${encodeURIComponent(name)}`}>查看完整结论卡 →</Link>
        )}
      </Question>
    </div>
  );
};
