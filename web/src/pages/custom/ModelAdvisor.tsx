import { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/client';
import type { components } from '../../types/api.generated';
import { trendLabel } from '../../utils/trend';

type Candidate = components['schemas']['AdviceCandidate'];
type Request = components['schemas']['ModelAdviceRequest'];
type Tag = NonNullable<Request['tags']>[number];
type ModelingSettings = {
  dataset?: string; models?: string[]; mode?: 'holdout' | 'rolling'; nTrain?: number;
  nTest?: number; refitEvery?: number; tune?: boolean; seed?: number;
};

const features: Array<[Tag, string]> = [
  ['imperfect_debugging', '不完全排错'],
  ['fault_introduction', '修复会引入新故障'],
  ['testing_effort', '测试投入变化'],
  ['s_shaped', 'S 型过程'],
  ['power_law', '幂律趋势'],
];
const referenceStatus = { verified: '已核实', title_mismatch: 'DOI 存在但标题不符', not_found: '未找到', unverified: '未核实' };
const stepLabels: Record<string, string> = {
  output: '输出', parse: '解析', structure: '结构检查', admission: '准入', fit: '训练拟合', score: '共同点评分',
};

function Rationale({ row }: { row: Candidate }) {
  const text = Array.from(row.rationale ?? '');
  let cursor = 0;
  const spans = row.rationale_numbers?.matches.map(match => {
    const before = text.slice(cursor, match.start).join('');
    const value = text.slice(match.start, match.end).join('');
    cursor = match.end;
    return <span key={match.start}>{before}{match.source === null
      ? <strong style={{ color: 'var(--rubric)' }} title="未匹配到训练摘要">{value}</strong>
      : match.weak ? value + '（弱匹配）' : value}</span>;
  });
  return <p><strong>AI 生成理由</strong> {spans}{text.slice(cursor).join('')}</p>;
}

const active = (value?: string) => value === 'queued' || value === 'running' || value === 'saving';

export function ModelAdvisor() {
  const settings = useLocation().state as ModelingSettings | null;
  const cache = useQueryClient();
  const [dataset, setDataset] = useState(settings?.dataset ?? '');
  const [train, setTrain] = useState(settings?.nTrain ?? 26);
  const [tags, setTags] = useState<Tag[]>([]);
  const [requirement, setRequirement] = useState('');
  const [useAI, setUseAI] = useState(false);
  const [search, setSearch] = useState(false);
  const [adviceId, setAdvice] = useState<string>();
  const [runId, setRun] = useState<string>();
  const [choice, setChoice] = useState<Candidate>();
  const [mode, setMode] = useState<'holdout' | 'rolling'>(settings?.mode ?? 'holdout');
  const [nTest, setNTest] = useState(settings?.nTest ?? 5);
  const datasets = useQuery({ queryKey: ['datasets'], queryFn: api.getDatasets });
  const configured = useQuery({ queryKey: ['assistant-status'], queryFn: api.getAssistantStatus, retry: false });
  const summary = datasets.data?.find(item => item.name === dataset);
  const grouped = summary?.data_kind === 'grouped_counts' || summary?.data_kind === 'cumulative_counts';
  const groups = useQuery({
    queryKey: ['advisor-groups', dataset],
    enabled: Boolean(dataset && grouped),
    queryFn: () => api.getDatasetObservations(dataset),
  });
  const count = grouped ? groups.data?.groups?.length : summary?.n_failures;
  const advice = useQuery({
    queryKey: ['model-advice', dataset, adviceId], enabled: !!adviceId,
    queryFn: () => api.getModelAdviceJob(dataset, adviceId!),
    refetchInterval: query => active(query.state.data?.status) ? 750 : false,
    retry: false,
  });
  const run = useQuery({
    queryKey: ['advisor-experiment-job', runId], enabled: !!runId,
    queryFn: () => api.getJob(runId!),
    refetchInterval: query => active(query.state.data?.status) ? 750 : false,
    retry: false,
  });
  const experiment = useQuery({
    queryKey: ['advisor-selected-experiment', run.data?.experiment_id],
    enabled: run.data?.status === 'done' && run.data.experiment_id != null,
    queryFn: () => api.getExperimentDetail(run.data!.experiment_id!),
  });
  const selected = experiment.data?.spec.selection as { model_key?: string } | undefined;
  const start = useMutation({
    mutationFn: () => api.startModelAdvice(dataset, {
      n_train: train, tags, requirement, use_ai: useAI, web_search: useAI && search,
    }),
    onSuccess: job => {
      cache.setQueryData(['model-advice', dataset, job.id], job);
      setAdvice(job.id);
    },
  });
  const cancel = useMutation({
    mutationFn: () => api.cancelModelAdviceJob(dataset, adviceId!),
    onSuccess: job => cache.setQueryData(['model-advice', dataset, job.id], job),
  });
  const cancelRun = useMutation({
    mutationFn: () => api.cancelJob(runId!),
    onSuccess: job => cache.setQueryData(['advisor-experiment-job', job.id], job),
  });
  const select = useMutation({
    mutationFn: (row: Candidate) => api.selectAdvisedModel(dataset, adviceId!, {
      candidate_id: row.id,
      experiment: {
        dataset, models: grouped
          ? (settings?.models ?? []).filter(model => model === 'go' || model === 'iss')
          : settings?.models ?? [],
        mode, tune: settings?.tune ?? false, seed: settings?.seed ?? 0, holdout_mode: 'conditional',
        ...(mode === 'rolling' ? { rolling: { start: train, refit_every: settings?.refitEvery ?? 1 } }
          : { n_train: train, n_test: nTest }),
      },
    }),
    onSuccess: (job, row) => {
      cache.setQueryData(['advisor-experiment-job', job.id], job);
      setRun(job.id);
      setChoice(row);
    },
  });
  const promote = useMutation({
    mutationFn: api.promoteAdvisedModel,
    onSuccess: () => {
      cache.invalidateQueries({ queryKey: ['models'] });
      cache.invalidateQueries({ queryKey: ['custom-models'] });
    },
  });
  const busy = start.isPending || active(advice.data?.status) || select.isPending || active(run.data?.status);
  const result = advice.data?.result;
  const errors = [datasets.error, groups.error, start.error, advice.error, cancel.error, select.error, run.error,
    cancelRun.error, promote.error].filter(Boolean);
  const validWindow = count != null && Number.isInteger(train) && train >= 2 && train < count;

  return <section id="model-advisor" className="parch-card">
    <h2>帮我找模型</h2>
    <p>AI 提出候选，系统验证并按训练段排名，用户选定以后才评估测试段。</p>
    <form onSubmit={event => {
      event.preventDefault();
      if (!validWindow || busy) return;
      setAdvice(undefined);
      setRun(undefined);
      setChoice(undefined);
      promote.reset();
      start.mutate();
    }}>
      <fieldset disabled={busy}>
        <legend>描述需求</legend>
        <label>推荐数据集 <select value={dataset} onChange={event => {
          setDataset(event.target.value); setAdvice(undefined); setRun(undefined); setChoice(undefined);
        }}>
          <option value="">请选择</option>
          {datasets.data?.map(item => <option key={item.name}>{item.name}</option>)}
        </select></label>{' '}
        {summary && <span>{grouped ? '分组计数' : '事件间隔'} · {count ?? '载入中'} {grouped ? '组' : '次失效'} · {summary.unit}</span>}{' '}
        <label>推荐训练点数 <input type="number" min={2} max={count === undefined ? undefined : count - 1}
          value={train} required onChange={event => {
            setTrain(Number(event.target.value)); setAdvice(undefined); setRun(undefined); setChoice(undefined);
          }} /></label>
        <div>{features.map(([tag, title]) => <label key={tag}>
          <input type="checkbox" checked={tags.includes(tag)} onChange={event =>
            setTags(event.target.checked ? [...tags, tag] : tags.filter(item => item !== tag))} />{title}{' '}
        </label>)}</div>
        <label>补充需求 <textarea maxLength={1000} value={requirement}
          onChange={event => setRequirement(event.target.value)} /></label>
        {configured.data?.configured ? <div>
          <label><input type="checkbox" checked={useAI} onChange={event => {
            setUseAI(event.target.checked);
            if (!event.target.checked) setSearch(false);
          }} />使用 DeepSeek 候选</label>{' '}
          <label><input type="checkbox" checked={search} disabled={!useAI}
            onChange={event => setSearch(event.target.checked)} />联网检索（会增加令牌用量）</label>
          <p>启用后，需求和训练段摘要会发送给 DeepSeek（第三方服务）。候选由 AI 提出，验证和排名由本系统完成。</p>
        </div> : <p>AI 未启用，仍可使用离线模型库。</p>}
        <button className="btn btn-primary" type="submit" disabled={!validWindow || busy}>开始模型推荐</button>
      </fieldset>
    </form>
    {errors.map((error, i) => <p role="alert" key={i}>{(error as Error).message}</p>)}
    {(advice.data?.error || run.data?.error) && <p role="alert">{advice.data?.error ?? run.data?.error}</p>}
    {active(advice.data?.status) && <p role="status">推荐进度 {advice.data?.stage ?? advice.data?.status}
      {' '}{advice.data?.done}/{advice.data?.total ?? '—'}{' '}
      <button className="btn" onClick={() => cancel.mutate()} disabled={advice.data?.cancel_requested}>取消推荐</button>
    </p>}
    {advice.data?.status === 'cancelled' && <p>推荐任务已取消。</p>}
    {result && <>
      <h3>现有模型评估</h3>
      <p>{result.assessment.adequate ? '现有模型可用' : '现有模型不足'} · 训练趋势 {trendLabel(result.assessment.trend)}</p>
      <ul>{result.assessment.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>
      <p>训练内验证尾段 {result.assessment.n_validation} 点，评分对象为{grouped ? '分组失效数' : '失效间隔'}。</p>
      <ul>{result.assessment.builtins.map(model => <li key={model.key}>
        {model.key} · {model.fit_status} · MAE {model.mae?.toPrecision(5) ?? '无'}（{model.n_common} 点）
      </li>)}</ul>
      <h3>候选模型</h3>
      <p>AI {result.ai.status === 'ok' ?
        result.ai.web_search_used ? '已使用联网检索' : '依据模型自身知识，未联网检索'
        : result.ai.reason} {result.ai.usage.total_tokens != null && '· ' + result.ai.usage.total_tokens + ' token'}</p>
      {result.ai.sent_context != null && <details><summary>本次发送给 DeepSeek 的内容</summary>
        {result.ai.context_truncated && <p>训练摘要已截断。</p>}<pre>{result.ai.sent_context}</pre>
      </details>}
      <label>选定后评估方式 <select value={mode} disabled={busy} onChange={event =>
        setMode(event.target.value as 'holdout' | 'rolling')}>
        <option value="holdout">留出</option><option value="rolling">滚动一步</option>
      </select></label>{' '}
      {mode === 'holdout' && <label>测试点数 <input type="number" min={1}
        value={nTest} disabled={busy} onChange={event => setNTest(Number(event.target.value))} /></label>}
      <div style={{ overflowX: 'auto' }}><table className="academic-table"><thead>
        <tr><th>候选与来源</th><th>公式</th><th>训练内 MAE</th><th>验证与出处</th><th>选择</th></tr>
      </thead><tbody>{result.candidates.map(row => <tr key={row.id}>
        <td>{row.rank ?? '—'} · {row.label}（{row.source === 'ai' ? 'AI' : '模型库'}）
          {row.equivalent_catalog_key && <span> · 与模型库 {row.equivalent_catalog_key} 等价</span>}
        </td>
        <td><code>{row.expression ?? '—'}</code></td>
        <td>{row.score?.mae?.toPrecision(5) ?? '无'}（{row.score?.n_common ?? 0} 点）</td>
        <td><details><summary>查看验证</summary>
          <ul>{row.verification.map(step => <li key={step.step}>
            {stepLabels[step.step] ?? step.step} · {step.status} {step.reason}
          </li>)}</ul>
          {row.parameters?.map(parameter => <p key={parameter.name}>
            {parameter.name} · {parameter.meaning} · {parameter.constraints}
          </p>)}
          {row.assumptions?.map(assumption => <p key={assumption}>{assumption}</p>)}
          {row.rationale != null && <Rationale row={row} />}
          <ul>{row.references.map((reference, i) => <li key={i}>
            {reference.title} · {referenceStatus[reference.status]}
          </li>)}</ul>
        </details></td>
        <td><button type="button" className="btn btn-sm" disabled={busy || row.rank == null ||
          (mode === 'holdout' && (!Number.isInteger(nTest) || nTest < 1 || count == null || train + nTest > count))}
          onClick={() => { promote.reset(); select.mutate(row); }}>
          选定并运行
        </button></td>
      </tr>)}</tbody></table></div>
    </>}
    {runId && <><h3>选定之后的评估</h3>
      <p role="status">{choice?.label} · {run.data?.status ?? '等待'} · {run.data?.done ?? 0}/{run.data?.total ?? '—'}</p>
      {active(run.data?.status) && <button className="btn" disabled={run.data?.cancel_requested}
        onClick={() => cancelRun.mutate()}>取消评估</button>}
      {experiment.data && <>
        <Link to={'/experiments/' + experiment.data.id}>查看选定后的实验结果</Link>{' '}
        {promote.data ? <p>已加入模型库 · {promote.data.key}</p> : <>
          <p>已保存为仅本次使用，公式快照随实验保存。</p>
          {selected?.model_key && <button className="btn" disabled={promote.isPending}
            onClick={() => promote.mutate(selected.model_key!)}>加入模型库</button>}
        </>}
      </>}
    </>}
  </section>;
}