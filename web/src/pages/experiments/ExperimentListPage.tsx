/**
 * 实验列表页面 (/experiments)
 * 按时间倒序列出最近的评测实验，点击行进入实验详情
 */

import React from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import { ActiveJobs } from '../../components/common/JobProgress';

const STATUS_BADGES: Record<string, { label: string; badgeClass: string }> = {
  ok: { label: '全部收敛 (OK)', badgeClass: 'badge-olive' },
  ok_with_missing: { label: '部分缺失 (Missing)', badgeClass: 'badge-amber' },
  partial_failure: { label: '部分失败 (Failed)', badgeClass: 'badge-rubric' },
};

export const ExperimentListPage: React.FC = () => {
  const navigate = useNavigate();

  const { data: experiments, isLoading, error } = useQuery({
    queryKey: ['experiments'],
    queryFn: () => api.getExperiments(50),
  });

  return (
    <div className="experiments-list-page">
      <header className="page-header">
        <div className="page-kicker">实验运行记录</div>
        <div className="page-title">
          <span>历史可靠性建模实验</span>
          <Link to="/modeling" className="btn btn-primary">
            ＋ 新建实验
          </Link>
        </div>
        <div className="ornament">
          <span />
        </div>
      </header>

      <ActiveJobs />

      {isLoading && (
        <div className="parch-card" style={{ textAlign: 'center', padding: '40px' }}>
          <span>正在载入历史实验列表...</span>
        </div>
      )}

      {error && (
        <div className="pitfall" role="alert">
          <div className="pitfall-title">实验列表获取失败</div>
          <div>{(error as Error).message}</div>
        </div>
      )}

      {!isLoading && !error && (
        <div className="table-wrap">
          <table className="academic-table" data-testid="experiments-table">
            <thead>
              <tr>
                <th>实验 ID</th>
                <th>评测数据集</th>
                <th>评测模式</th>
                <th>求解状态</th>
                <th className="text-right">随机种子</th>
                <th>代码版本 (Git)</th>
                <th>完成时间</th>
                <th className="text-center">操作</th>
              </tr>
            </thead>
            <tbody>
              {(!experiments || experiments.length === 0) ? (
                <tr>
                  <td colSpan={8} style={{ textAlign: 'center', padding: '32px', color: 'var(--ink-soft)' }}>
                    暂无实验记录。请前往「建模」页新建首个评测实验。
                  </td>
                </tr>
              ) : (
                experiments.map((exp) => {
                  const sMeta = STATUS_BADGES[exp.status] || {
                    label: exp.status,
                    badgeClass: 'badge',
                  };
                  return (
                    <tr
                      key={exp.id}
                      style={{ cursor: 'pointer' }}
                      onClick={() => navigate(`/experiments/${exp.id}`)}
                    >
                      <td className="font-mono" style={{ fontWeight: 700, color: 'var(--rubric)' }}>
                        #{exp.id}
                      </td>
                      <td style={{ fontWeight: 600 }}>{exp.dataset}</td>
                      <td>
                        {exp.mode === 'holdout' ? '时间顺序留出 (Holdout)' : '滚动一步 (Rolling)'}
                      </td>
                      <td>
                        <span className={`badge ${sMeta.badgeClass}`}>
                          {sMeta.label}
                        </span>
                      </td>
                      <td className="text-right font-mono">{exp.seed}</td>
                      <td className="font-mono" style={{ fontSize: '12px' }}>
                        {exp.git_commit || '—'}
                      </td>
                      <td className="font-mono" style={{ fontSize: '12px' }}>
                        {exp.finished_at}
                      </td>
                      <td className="text-center">
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={(e) => {
                            e.stopPropagation();
                            navigate(`/experiments/${exp.id}`);
                          }}
                        >
                          详情 →
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
