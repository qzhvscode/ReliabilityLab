import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import { EChart } from '../../components/common/EChart';
import type { ProfileSurface } from '../../types/api';
import { formatScientific } from '../../utils/format';
import { buildSurfaceChartOption } from '../../utils/surfaceChart';

export function SolverWalkthrough({ dataset, model, surface }: {
  dataset: string;
  model: 'go' | 'iss';
  surface?: ProfileSurface;
}) {
  const [requested, setRequested] = useState(false);
  const [attemptIndex, setAttemptIndex] = useState<number>();
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const { data, error, isFetching } = useQuery({
    queryKey: ['solver-trace', dataset, model],
    queryFn: () => api.getSolverTrace(dataset, model),
    enabled: requested,
    retry: false,
  });
  const selected = attemptIndex ?? data?.selected_start ?? 0;
  const attempt = data?.attempts[selected];
  const end = Math.max(0, (attempt?.points.length ?? 1) - 1);
  useEffect(() => {
    if (!playing || step >= end) return;
    const timer = window.setTimeout(() => setStep(step + 1), 500);
    return () => window.clearTimeout(timer);
  }, [end, playing, step]);
  const point = attempt?.points[step];
  const visible = attempt?.points.slice(0, step + 1) ?? [];
  const coords = visible.flatMap(({ x }) =>
    x[0] == null || x[1] == null ? [] : [[x[0], x[1]] as [number, number]]
  );
  const finalVisible = data?.status === 'ok' && data.params && attempt?.selected &&
    attempt.stage === 'confirmation' && step === end;
  return (
    <div data-testid={'trace-' + model}>
      {surface && <EChart options={buildSurfaceChartOption(surface, coords, !!data && !finalVisible)} height={320} />}
      <button className="btn btn-sm" disabled={isFetching} onClick={() => setRequested(true)}>
        {isFetching ? '正在计算轨迹…' : '查看求解轨迹'}
      </button>
      {error && <p role="alert">{error.message}</p>}
      {data && (
        <>
          <p>拟合状态 <strong>{data.status}</strong>{data.warnings.length ? ' · ' + data.warnings.join('。') : ''}</p>
          {attempt && (
            <>
              <label>优化起点{' '}
                <select aria-label="优化起点" value={selected} onChange={event => {
                  setAttemptIndex(Number(event.target.value));
                  setStep(0);
                  setPlaying(false);
                }}>
                  {data.attempts.map((item, index) => (
                    <option key={index} value={index}>
                      {item.stage === 'profile' ? '剖面搜索' : 'MLE 确认'} {index + 1}
                      {item.selected ? '（采用）' : ''}
                    </option>
                  ))}
                </select>
              </label>{' '}
              <button className="btn btn-sm" disabled={end === 0} onClick={() => {
                if (step >= end) { setStep(0); setPlaying(true); }
                else setPlaying(value => !value);
              }}>{playing && step < end ? '暂停' : '播放'}</button>{' '}
              <button className="btn btn-sm" disabled={step >= end} onClick={() => {
                setPlaying(false);
                setStep(step + 1);
              }}>下一步</button>
              <p data-testid="solver-step">第 {step + 1} / {end + 1} 点 · {step === 0 ? '起点' : '迭代'}</p>
              {point && <p>{data.param_names.map((name, index) =>
                name + ' = ' + formatScientific(point.x[index])
              ).join('，')}，负对数似然 {formatScientific(point.fun)}</p>}
              {finalVisible && <strong data-testid="solver-final">已到达最终估计</strong>}
            </>
          )}
          {data.status !== 'ok' && <p>当前拟合无可报告的最终估计。</p>}
        </>
      )}
    </div>
  );
}

export function GM11Walkthrough({ dataset }: { dataset: string }) {
  const [requested, setRequested] = useState(false);
  const [step, setStep] = useState(0);
  const { data, error, isFetching } = useQuery({
    queryKey: ['gm11-steps', dataset],
    queryFn: () => api.getGM11Steps(dataset, dataset === 'ntds' ? 26 : undefined),
    enabled: requested,
    retry: false,
  });
  const stages = data ? [
    { label: '窗口内的原始失效时刻', rows: data.original.map(value => [value]) },
    { label: '一次累加', rows: data.accumulated.map(value => [value]) },
    { label: '紧邻均值', rows: data.adjacent_means.map(value => [value]) },
    { label: '矩阵 B 与向量 Y', rows: data.matrix_b.map((row, index) => [...row, data.vector_y[index]]) },
    { label: '无正则最小二乘 a、b', rows: [[data.a, data.b]] },
    { label: data.response_formula, rows: data.response.map(value => [value]) },
    { label: '累减还原失效时刻', rows: data.restored.map(value => [value]) },
  ] : [];
  return (
    <section className="chart-card" data-testid="gm11-walkthrough">
      <h2>GM(1,1) 分步演示</h2>
      <button className="btn btn-sm" disabled={isFetching} onClick={() => setRequested(true)}>
        {isFetching ? '正在计算…' : '开始分步演示'}
      </button>
      {error && <p role="alert">{error.message}</p>}
      {data && (
        <>
          <p>使用前 {data.n_train} 个失效中的最后 {data.m} 个时刻，单位 {data.unit}。</p>
          {stages.slice(0, step + 1).map((stage, index) => (
            <table key={stage.label} className="academic-table">
              <caption>{index + 1}. {stage.label}</caption>
              <tbody>{stage.rows.map((row, i) => (
                <tr key={i}>{row.map((value, j) => <td key={j}>{formatScientific(value)}</td>)}</tr>
              ))}</tbody>
            </table>
          ))}
          {step === stages.length - 1 && <p>下一失效间隔 {formatScientific(data.next_interval)} {data.unit}</p>}
          <button disabled={step >= stages.length - 1} className="btn btn-sm" onClick={() => setStep(step + 1)}>
            展开下一步
          </button>
        </>
      )}
    </section>
  );
}
