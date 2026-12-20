/**
 * 自定义公式模型：填写均值函数 m(t)，通过后端准入测试后才能保存并参与评测。
 * 公式由后端的受限解析器求值，不执行任何代码；准入结论全部来自后端。
 */

import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/client';
import { ModelAdvisor } from './ModelAdvisor';

const EXAMPLES: Array<[string, string, string]> = [
  ['delayed_s', 'a*(1-(1+b*t)*exp(-b*t))', '延迟 S 型（Yamada）'],
  ['weibull', 'a*(1-exp(-b*t^c))', 'Weibull 型'],
  ['power', 'a*t^b', '幂律（Duane / Crow）'],
];

export const CustomModelPage: React.FC = () => {
  const client = useQueryClient();
  const [key, setKey] = useState('delayed_s');
  const [expression, setExpression] = useState(EXAMPLES[0][1]);
  const [description, setDescription] = useState('');
  const body = { key: key.trim(), expression, description: description.trim() };
  const saved = useQuery({ queryKey: ['custom-models'], queryFn: api.getCustomModels });
  const refresh = () => {
    client.invalidateQueries({ queryKey: ['custom-models'] });
    client.invalidateQueries({ queryKey: ['models'] });
  };
  const check = useMutation({ mutationFn: api.checkCustomModel });
  const save = useMutation({ mutationFn: api.saveCustomModel, onSuccess: refresh });
  const retire = useMutation({ mutationFn: api.retireAdvisedModel, onSuccess: refresh });
  const remove = useMutation({ mutationFn: api.deleteCustomModel, onSuccess: refresh });
  const edit = (k: string, e: string) => {
    setKey(k);
    setExpression(e);
    check.reset();
    save.reset();
  };
  const report = check.data;
  const busy = check.isPending || save.isPending;
  const current = report && report.key === body.key && report.expression === body.expression.trim();

  return (
    <div>
      <div className="page-header">
        <div className="page-kicker">自定义模型</div>
        <h1 className="page-title">填一个均值函数，就是一个模型</h1>
      </div>
      <p style={{ margin: '14px 0', color: 'var(--ink-soft)' }}>
        写出累计失效的均值函数 m(t)，强度 λ(t) 与似然由系统自动得到。参数一律为正，最多 4 个；可用 + − * / ^ 和 exp、expm1、log、log1p、sqrt、tanh；要求 m(0) = 0 且不减。公式模型可用于事件数据，分组评测可在下方推荐向导中运行。
      </p>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 14 }}>
        {EXAMPLES.map(([k, e, label]) => (
          <button key={k} type="button" className="btn btn-sm" onClick={() => { edit(k, e); setDescription(''); }}>{label}</button>
        ))}
      </div>
      <form
        className="parch-card"
        style={{ padding: 18, marginBottom: 24 }}
        onSubmit={(e) => {
          e.preventDefault();
          save.reset();
          check.mutate(body);
        }}
      >
        <label className="form-label">名称（小写字母开头，2–16 位）
          <input className="form-control" aria-label="模型名称" value={key} onChange={(e) => edit(e.target.value, expression)} />
        </label>
        <label className="form-label">m(t) =
          <input className="form-control font-mono" aria-label="均值函数" value={expression} maxLength={200} onChange={(e) => edit(key, e.target.value)} />
        </label>
        <label className="form-label">简介（选填，显示在建模页；常见模型留空会自动填写）
          <input className="form-control" aria-label="模型简介" value={description} maxLength={60} onChange={(e) => setDescription(e.target.value)} />
        </label>
        <button type="submit" className="btn" disabled={busy}>{check.isPending ? '正在做准入测试...' : '准入测试'}</button>{' '}
        <button type="button" className="btn btn-primary" disabled={busy || !current || !report?.admitted} onClick={() => save.mutate(body)}>
          {save.isPending ? '保存中...' : '保存并启用'}
        </button>
        {[check.error, save.error, remove.error, retire.error].filter(Boolean).map((e, i) => (
          <div key={i} className="pitfall" role="alert" style={{ marginTop: 10 }}>{(e as Error).message}</div>
        ))}
        {save.data && <div className="info-callout" style={{ marginTop: 10 }}>已保存 {save.data.key}。<Link to="/modeling">去建模页使用 →</Link></div>}
      </form>

      {report && current && (
        <section style={{ marginBottom: 30 }}>
          <h3 className="section-title"><span className="n">壹</span> 准入测试：{report.admitted ? '通过' : '未通过'}</h3>
          <div className="chart-note">参数：{report.params.join('、')}。通过只说明行为合规，不代表模型适合你的数据。</div>
          <table className="academic-table" data-testid="admission-table">
            <thead><tr><th>检查</th><th>结果</th><th>说明</th></tr></thead>
            <tbody>
              {report.checks.map((c) => (
                <tr key={c.code}>
                  <td>{c.title}</td>
                  <td><span className={`badge ${c.skipped ? 'badge-amber' : c.passed ? 'badge-olive' : 'badge-rubric'}`}>{c.skipped ? '不适用' : c.passed ? '通过' : '失败'}</span></td>
                  <td>{c.detail || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <ModelAdvisor />
      <h3 className="section-title"><span className="n">贰</span> 已启用的公式</h3>
      {saved.data?.length ? (
        <table className="academic-table">
          <tbody>
            {saved.data.map((m) => (
              <tr key={m.key}>
                <td className="font-mono">{m.key}</td>
                <td>{m.display_name}<div className="chart-note">{m.description}</div></td>
                <td className="font-mono">{m.expression}</td>
                <td><button type="button" className="btn btn-sm" onClick={() => window.confirm(`删除 ${m.key}？已有实验不受影响。`) && remove.mutate(m.key)}>删除</button>{' '}
                  <button type="button" className="btn btn-sm" onClick={() => retire.mutate(m.key)}>停用</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : <span className="null-text">无</span>}
    </div>
  );
};
