import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { api } from '../../api/client';
import type { SimulationCoverage, SimulationRequest } from '../../types/api';

type Model = SimulationRequest['model'];
const defaults: Record<Model, Record<string, string>> = {
  go: { a: '240', b: '0.01' },
  mo: { lambda0: '0.4', theta: '0.04' },
  delayed_s: { a: '240', b: '0.01' },
};
const labels = {
  queued: '排队中', running: '运行中', done: '已完成', failed: '失败', cancelled: '已取消',
};

function formatCoverage(c: SimulationCoverage) {
  if (c.rate == null || c.lower == null || c.upper == null) return '无有效样本';
  const percent = (v: number) => (100 * v).toFixed(1) + '%';
  return c.covered + '/' + c.total + ' · ' + percent(c.rate) +
    ' [' + percent(c.lower) + ', ' + percent(c.upper) + ']';
}

export function SimulationPage() {
  const [model, setModel] = useState<Model>('go');
  const [params, setParams] = useState(defaults.go);
  const [horizon, setHorizon] = useState('300');
  const [reps, setReps] = useState('200');
  const [seed, setSeed] = useState('0');
  const [id, setId] = useState<string>();
  const cache = useQueryClient();
  const job = useQuery({
    queryKey: ['simulation-job', id],
    queryFn: () => api.getSimulationJob(id!),
    enabled: Boolean(id),
    retry: false,
    refetchInterval: query =>
      query.state.status === 'error' ? false :
      !query.state.data || ['queued', 'running'].includes(query.state.data.status) ? 750 : false,
  });
  const start = useMutation({
    mutationFn: api.startSimulationJob,
    onSuccess: result => {
      cache.setQueryData(['simulation-job', result.id], result);
      setId(result.id);
    },
  });
  const cancel = useMutation({
    mutationFn: api.cancelSimulationJob,
    onSuccess: result => cache.setQueryData(['simulation-job', result.id], result),
  });
  const active = job.data?.status === 'running' || job.data?.status === 'queued';
  const result = job.data?.result;
  return (
    <main>
      <h1 className="page-title">模拟实验室</h1>
      <p>模拟数据 · 用已知真值检验参数估计与区间覆盖。</p>
      <form className="parch-card" onSubmit={event => {
        event.preventDefault();
        start.mutate({
          model, params: Object.fromEntries(Object.entries(params).map(([key, value]) => [key, Number(value)])),
          horizon: Number(horizon), reps: Number(reps), seed: Number(seed),
        });
      }}>
        <fieldset disabled={start.isPending || active}>
          <label>模型 <select value={model} onChange={event => {
            const next = event.target.value as Model;
            setModel(next);
            setParams(defaults[next]);
          }}>
            <option value="go">GO</option><option value="mo">MO</option>
            <option value="delayed_s">延迟 S 型</option>
          </select></label>{' '}
          {Object.entries(params).map(([key, value]) => (
            <label key={key}>真值 {key}{' '}
              <input type="number" step="any" required value={value}
                onChange={event => setParams({ ...params, [key]: event.target.value })} />
            </label>
          ))}{' '}
          <label>观测时长 <input type="number" step="any" max={1e9} required value={horizon}
            onChange={event => setHorizon(event.target.value)} /></label>{' '}
          <label>重复次数 <input type="number" min={1} max={2000} required value={reps}
            onChange={event => setReps(event.target.value)} /></label>{' '}
          <label>随机种子 <input type="number" min={0} max={Number.MAX_SAFE_INTEGER} required value={seed}
            onChange={event => setSeed(event.target.value)} /></label>{' '}
          <button className="btn btn-primary" type="submit">运行模拟</button>
        </fieldset>
      </form>
      {(start.error || job.error || cancel.error) && <p role="alert">
        {(start.error || job.error || cancel.error)?.message}
      </p>}
      {job.data && <section className="chart-card" aria-label="模拟任务状态">
        <p role="status">{labels[job.data.status]} · {job.data.done}/{job.data.total}</p>
        {job.data.error && <p role="alert">{job.data.error}</p>}
        {active && <button className="btn" disabled={cancel.isPending || job.data.cancel_requested}
          onClick={() => cancel.mutate(job.data!.id)}>取消模拟</button>}
      </section>}
      {result && <section className="chart-card">
        <h2>模拟数据 · 覆盖率</h2>
        <p>{result.method} 期望失效数 {result.expected_events.toPrecision(5)}。</p>
        <p>拟合状态 {Object.entries(result.statuses).map(([key, count]) => key + ' ' + count).join('，')}</p>
        <p>方括号为覆盖率的二项 95% 区间。全样本列将非 OK 拟合视为未覆盖。</p>
        <div className="table-scroll"><table className="academic-table">
          <thead><tr>{['参数','真值','偏差','RMSE','Wald · 仅 OK','Wald · 全样本','剖面 · 仅 OK','剖面 · 全样本'].map(label =>
            <th key={label} scope="col">{label}</th>)}</tr></thead>
          <tbody>{Object.entries(result.parameters).map(([key, p]) => <tr key={key}>
            <th scope="row">{key}</th><td>{p.truth}</td>
            <td>{p.bias?.toPrecision(5) ?? '无'}</td><td>{p.rmse?.toPrecision(5) ?? '无'}</td>
            {[p.wald_ok, p.wald_all, p.profile_ok, p.profile_all].map((c, index) =>
              <td key={index}>{formatCoverage(c)}</td>)}
          </tr>)}</tbody>
        </table></div>
        <details><summary>逐次复测记录</summary>
          <table className="academic-table"><thead><tr>
            <th>种子</th><th>失效数</th><th>拟合状态</th><th>原因</th>
          </tr></thead><tbody>{result.replications.map(r =>
            <tr key={r.seed}><td>{r.seed}</td><td>{r.n_events}</td><td>{r.status}</td><td>{r.reason || '—'}</td></tr>
          )}</tbody></table>
        </details>
      </section>}
    </main>
  );
}
