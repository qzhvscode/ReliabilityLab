/**
 * 数据集列表页面 (/datasets)
 * 学术三线表格、按趋势类别筛选、内置/上传来源标注、点击行跳转详情及导入弹窗
 */

import React, { useState, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api, type ApiError } from '../../api/client';
import { UploadDialog } from '../../components/datasets/UploadDialog';
import { TREND_LABELS } from '../../utils/trend';
import type { DatasetSummary } from '../../types/api';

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

  const queryClient = useQueryClient();
  const [deleting, setDeleting] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const handleDelete = async (name: string) => {
    if (!window.confirm(`删除数据集 ${name}？它的批注会一并删除，不能恢复。`)) return;
    setDeleteError(null);
    setDeleting(name);
    try {
      try {
        await api.deleteDataset(name);
      } catch (err) {
        const { code, message } = err as ApiError;
        if (code !== 'dataset_in_use') throw err;
        if (!window.confirm(`${message}。连同这些实验一起删除？不能恢复。`)) return;
        await api.deleteDataset(name, true);
      }
      // 同名数据可能重新导入，旧的分析结果不能留在缓存里
      queryClient.removeQueries({ predicate: (query) => query.queryKey.includes(name) });
      await queryClient.invalidateQueries();
    } catch (err) {
      setDeleteError((err as Error).message);
    } finally {
      setDeleting(null);
    }
  };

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
            {Object.entries(TREND_LABELS).map(([key, { label }]) => (
              <option key={key} value={key}>
                {label} ({datasets?.filter((d) => d.trend === key).length ?? 0})
              </option>
            ))}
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

      {deleteError && (
        <div className="pitfall" role="alert">
          <div className="pitfall-title">删除失败</div>
          <div>{deleteError}</div>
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
                        {source === 'upload' && (
                          <button
                            type="button"
                            className="btn btn-sm"
                            style={{ marginLeft: 6 }}
                            aria-label={`删除 ${d.name}`}
                            disabled={deleting !== null}
                            onClick={(e) => {
                              e.stopPropagation();
                              void handleDelete(d.name);
                            }}
                          >
                            {deleting === d.name ? '删除中…' : '删除'}
                          </button>
                        )}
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
