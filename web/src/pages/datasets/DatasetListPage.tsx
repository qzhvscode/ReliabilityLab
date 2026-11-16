/**
 * 数据集列表页面 (/datasets)
 * 学术三线表格、按趋势类别筛选、内置/上传来源标注、点击行跳转详情及导入弹窗
 */

import React, { useState, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import { UploadDialog } from '../../components/datasets/UploadDialog';
import type { DatasetSummary } from '../../types/api';

const TREND_LABELS: Record<string, { label: string; badgeClass: string }> = {
  growth: { label: '可靠性增长', badgeClass: 'badge-olive' },
  s_shaped: { label: 'S 型增长', badgeClass: 'badge-indigo' },
  stable: { label: '平稳/齐次', badgeClass: 'badge-amber' },
  deterioration: { label: '可靠性退化', badgeClass: 'badge-rubric' },
  insufficient_evidence: { label: '证据不足', badgeClass: 'badge' },
};

const DATA_KIND_LABELS: Record<string, string> = {
  interfailure_times: '失效间隔时间',
  failure_times: '失效时刻',
  grouped_counts: '分组计数',
};

export const DatasetListPage: React.FC = () => {
  const navigate = useNavigate();
  const [trendFilter, setTrendFilter] = useState<string>('all');
  const [isUploadOpen, setIsUploadOpen] = useState(false);

  const { data: datasets, isLoading, error, refetch } = useQuery({
    queryKey: ['datasets'],
    queryFn: api.getDatasets,
  });

  const filteredDatasets = useMemo(() => {
    if (!datasets) return [];
    if (trendFilter === 'all') return datasets;
    return datasets.filter((d: DatasetSummary) => d.trend === trendFilter);
  }, [datasets, trendFilter]);

  return (
    <div className="dataset-list-page">
      <header className="page-header">
        <div className="page-kicker">可靠性数据资产</div>
        <div className="page-title">
          <span>软件失效观测数据集</span>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setIsUploadOpen(true)}
          >
            ＋ 导入外部数据
          </button>
        </div>
        <div className="ornament">
          <span />
        </div>
      </header>

      {/* 筛选与概览控制条 */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '12px',
          marginBottom: '16px',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <span style={{ fontSize: '13.5px', fontWeight: 600, color: 'var(--ink-soft)' }}>
            趋势类别筛选：
          </span>
          <select
            className="form-control"
            value={trendFilter}
            onChange={(e) => setTrendFilter(e.target.value)}
            style={{ minWidth: '150px' }}
          >
            <option value="all">全部趋势 ({datasets?.length || 0})</option>
            <option value="growth">可靠性增长 (growth)</option>
            <option value="s_shaped">S 型增长 (s_shaped)</option>
            <option value="stable">平稳/齐次 (stable)</option>
            <option value="deterioration">可靠性退化 (deterioration)</option>
            <option value="insufficient_evidence">证据不足 (insufficient_evidence)</option>
          </select>
        </div>

        <div style={{ fontSize: '13px', color: 'var(--ink-soft)' }}>
          显示 <b>{filteredDatasets.length}</b> 个数据集
        </div>
      </div>

      {isLoading && (
        <div className="parch-card" style={{ textAlign: 'center', padding: '40px' }}>
          <span>正在加载数据集列表...</span>
        </div>
      )}

      {error && (
        <div className="pitfall" role="alert">
          <div className="pitfall-title">数据加载失败</div>
          <div>{(error as Error).message}</div>
        </div>
      )}

      {!isLoading && !error && (
        <div className="table-wrap">
          <table className="academic-table" data-testid="dataset-table">
            <thead>
              <tr>
                <th>数据集名称</th>
                <th>数据来源</th>
                <th>统计口径</th>
                <th>时间单位</th>
                <th className="text-right">观测数 (n)</th>
                <th>删失</th>
                <th>初判趋势类别</th>
                <th>推荐候选族</th>
                <th className="text-center">操作</th>
              </tr>
            </thead>
            <tbody>
              {filteredDatasets.length === 0 ? (
                <tr>
                  <td colSpan={9} style={{ textAlign: 'center', padding: '32px', color: 'var(--ink-soft)' }}>
                    暂无符合筛选条件的数据集
                  </td>
                </tr>
              ) : (
                filteredDatasets.map((d) => {
                  const trendMeta = TREND_LABELS[d.trend] || { label: d.trend, badgeClass: 'badge' };
                  const source = d.source || 'builtin';
                  return (
                    <tr
                      key={d.name}
                      style={{ cursor: 'pointer' }}
                      onClick={() => navigate(`/datasets/${encodeURIComponent(d.name)}`)}
                    >
                      <td style={{ fontWeight: 700, color: 'var(--rubric)' }}>
                        {d.name}
                      </td>
                      <td>
                        {source === 'upload' ? (
                          <span className="badge badge-amber">上传</span>
                        ) : (
                          <span className="badge">内置</span>
                        )}
                      </td>
                      <td>{DATA_KIND_LABELS[d.data_kind] || d.data_kind}</td>
                      <td className="font-mono">{d.unit}</td>
                      <td className="text-right font-mono">{d.n_failures}</td>
                      <td>{d.censored ? '是' : '否'}</td>
                      <td>
                        <span className={`badge ${trendMeta.badgeClass}`}>
                          {trendMeta.label}
                        </span>
                      </td>
                      <td className="font-mono" style={{ fontSize: '12.5px' }}>
                        {d.recommended_families.join(', ') || '—'}
                      </td>
                      <td className="text-center">
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={(e) => {
                            e.stopPropagation();
                            navigate(`/datasets/${encodeURIComponent(d.name)}`);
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

      <UploadDialog
        isOpen={isUploadOpen}
        onClose={() => setIsUploadOpen(false)}
        onSuccess={() => refetch()}
      />
    </div>
  );
};
