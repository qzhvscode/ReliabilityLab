/**
 * 泄漏审计（H5）：同一组成员、同一测试段，只改变组合权重的信息来源。
 * 所有数值来自后端，本页只展示。
 */

import React, { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import { formatScientific } from '../../utils/format';
import { Term } from '../../components/common/Term';

const APPROACH: Record<string, string> = {
  A: 'A 泄漏：用测试段真值定权',
  B: 'B 无泄漏：训练段验证尾段定权',
  C: 'C 无泄漏：逐步只用之前的误差',
};
const METHOD: Record<string, string> = { equal: '等权', mse: '均方误差倒数', var: '方差倒数', plr: '序列似然比' };

export const AuditPage: React.FC = () => {
  const [params] = useSearchParams();
  const [name, setName] = useState(params.get('dataset') || 'ntds');
  const [train, setTrain] = useState('26');
  const [test, setTest] = useState('5');
  const [tail, setTail] = useState('4');
  const [submitted, setSubmitted] = useState<null | { name: string; n_train: number; n_test: number; tail: number }>(null);
  const datasets = useQuery({ queryKey: ['datasets'], queryFn: api.getDatasets });
  const audit = useQuery({
    queryKey: ['audit', submitted],
    queryFn: () => api.getDatasetAudit(submitted!.name, submitted!),
    enabled: submitted != null,
    staleTime: Infinity,
  });
  const values = [train, test, tail].map(Number);
  const valid = values.every(Number.isInteger) && values[0] > 0 && values[1] > 0 && values[2] >= 0;
  const methods = Array.from(new Set((audit.data?.rows ?? []).map((r) => r.method)));
  const cell = (approach: string, method: string) => audit.data?.rows.find((r) => r.approach === approach && r.method === method);

  return (
    <div>
      <div className="page-header">
        <div className="page-kicker">H5 泄漏审计</div>
        <h1 className="page-title">组合权重有没有偷看答案</h1>
      </div>
      <p style={{ margin: '14px 0', color: 'var(--ink-soft)' }}>
        三种做法使用同一组成员、同一测试段和同一套权重公式，差异只来自定权时用到的信息。A 复现示例工程的做法，不能作为预测能力的依据。
      </p>
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'end', marginBottom: 20 }}>
        <label className="form-label">数据集
          <select className="form-control" aria-label="审计数据集" value={name} onChange={(e) => setName(e.target.value)}>
            {(datasets.data ?? [{ name, data_kind: '' }]).filter((d) => d.data_kind !== 'grouped_counts').map((d) => <option key={d.name}>{d.name}</option>)}
          </select>
        </label>
        <label className="form-label">训练段<input className="form-control" aria-label="训练段" value={train} onChange={(e) => setTrain(e.target.value)} /></label>
        <label className="form-label">测试段<input className="form-control" aria-label="测试段" value={test} onChange={(e) => setTest(e.target.value)} /></label>
        <label className="form-label">验证尾段（0 为 20%）<input className="form-control" aria-label="验证尾段" value={tail} onChange={(e) => setTail(e.target.value)} /></label>
        <button type="button" className="btn btn-primary" disabled={!valid || audit.isFetching} onClick={() => setSubmitted({ name, n_train: values[0], n_test: values[1], tail: values[2] })}>
          {audit.isFetching ? '审计中，可能需要数十秒...' : '运行审计'}
        </button>
      </div>
      {!valid && <div className="pitfall" role="alert">三个窗口须为整数，训练段与测试段须为正</div>}
      {audit.error && <div className="pitfall" role="alert">{(audit.error as Error).message}</div>}
      {audit.data && !audit.isFetching && (
        <>
          <h3 className="section-title"><span className="n">壹</span> 三种做法的 MAE（测试段 {audit.data.n_test} 点）</h3>
          <div className="table-wrap">
            <table className="academic-table" data-testid="audit-table">
              <thead><tr><th>做法</th>{methods.map((m) => <th key={m} className="text-right">{METHOD[m] ?? m}</th>)}</tr></thead>
              <tbody>
                {['A', 'B', 'C'].map((a) => (
                  <tr key={a}>
                    <td>{APPROACH[a]}</td>
                    {methods.map((m) => {
                      const row = cell(a, m);
                      return <td key={m} className="text-right font-mono" title={row?.note || undefined}>{formatScientific(row?.metrics.mae)}</td>;
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="chart-note">等权不使用任何误差，三行应当相同。最优单模型（覆盖率 ≥ 50%）：{audit.data.best_single ?? '无'}。悬停数值可看备注。</div>
          <h3 className="section-title" style={{ marginTop: 28 }}><span className="n">贰</span> 成员覆盖与单独成绩</h3>
          <div className="table-wrap">
            <table className="academic-table">
              <thead><tr><th>成员</th><th className="text-right">有效点</th><th className="text-right">MAE</th><th className="text-right">RMSE</th><th className="text-right">AE<Term k="ae" /></th></tr></thead>
              <tbody>
                {audit.data.members.map((m) => (
                  <tr key={m.model}>
                    <td className="font-mono">{m.model}</td>
                    <td className="text-right font-mono">{m.n_used}/{m.n_total}</td>
                    <td className="text-right font-mono">{formatScientific(m.metrics.mae)}</td>
                    <td className="text-right font-mono">{formatScientific(m.metrics.rmse)}</td>
                    <td className="text-right font-mono">{formatScientific(m.metrics.ae)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="chart-note">各成员在自己的有效点上评分，有效点不同的成员之间不能直接比较。</div>
        </>
      )}
    </div>
  );
};
