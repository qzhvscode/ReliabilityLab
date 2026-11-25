/**
 * 解读面板：展示后端按规则生成的结论。三种写法是同一条结论，只切换显示，不改写内容。
 */

import React, { useState } from 'react';
import type { FindingOut } from '../../types/api';

type Mode = 'statement' | 'method' | 'principle';
const MODES: Array<[Mode, string]> = [
  ['statement', '结论'],
  ['method', '方法与依据'],
  ['principle', '原理与局限'],
];
const LEVELS: Record<string, [string, string]> = {
  warning: ['badge badge-rubric', '警示'],
  notice: ['badge badge-amber', '注意'],
  info: ['badge badge-olive', '结论'],
};

export const FindingList: React.FC<{ findings: FindingOut[]; mode: Mode }> = ({ findings, mode }) => (
  <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
    {findings.map((f, i) => {
      const [cls, label] = LEVELS[f.level] ?? ['badge', f.level];
      return (
        <li key={`${f.code}-${f.model ?? ''}-${i}`} data-testid={`finding-${f.code}`} style={{ padding: '7px 0', borderBottom: '1px dashed var(--rule-light)' }}>
          <span className={cls} style={{ marginRight: 8 }}>{label}</span>
          <span>{f.statement}</span>
          {mode !== 'statement' && (
            <div style={{ marginTop: 4, fontSize: '13px', color: 'var(--ink-soft)' }}>{f[mode]}</div>
          )}
        </li>
      );
    })}
  </ul>
);

export const FindingsPanel: React.FC<{ findings: FindingOut[]; title?: string }> = ({ findings, title = '结果解读' }) => {
  const [mode, setMode] = useState<Mode>('statement');
  const [onlyAlerts, setOnlyAlerts] = useState(false);
  const alerts = findings.filter((f) => f.level !== 'info');
  const shown = onlyAlerts ? alerts : findings;
  return (
    <section className="parch-card" data-testid="findings-panel" style={{ padding: '16px 20px', marginBottom: 24 }}>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center', marginBottom: 8 }}>
        <b style={{ marginRight: 'auto' }}>◆ {title}</b>
        {MODES.map(([key, label]) => (
          <button key={key} type="button" className={`btn btn-sm ${mode === key ? 'btn-primary' : ''}`} aria-pressed={mode === key} onClick={() => setMode(key)}>
            {label}
          </button>
        ))}
        <label style={{ fontSize: '13px' }}>
          <input type="checkbox" checked={onlyAlerts} onChange={(e) => setOnlyAlerts(e.target.checked)} /> 只看需注意的（{alerts.length}）
        </label>
      </div>
      {shown.length > 0 ? <FindingList findings={shown} mode={mode} /> : <span className="null-text">无</span>}
      <div className="chart-note">由后端按固定规则从计算结果生成，不含人工或 AI 改写。</div>
    </section>
  );
};
