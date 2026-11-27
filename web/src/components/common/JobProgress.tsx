/**
 * 后台实验进度：只显示后端报告的步数，不推算剩余时间
 */

import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api, type ApiError } from '../../api/client';
import type { JobOut } from '../../types/api';

const LABELS: Record<JobOut['status'], string> = {
  queued: '排队中',
  running: '运行中',
  saving: '正在保存',
  done: '已完成',
  failed: '失败',
  cancelled: '已取消',
};
const isActive = (status?: string) => status === 'queued' || status === 'running' || status === 'saving';

export const JobProgress: React.FC<{ id: string; onClose: () => void }> = ({ id, onClose }) => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [cancelError, setCancelError] = useState<string | null>(null);
  const { data: job, error } = useQuery({
    queryKey: ['job', id],
    queryFn: () => api.getJob(id),
    retry: (count, err) => (err as ApiError).status !== 404 && count < 5,
    refetchInterval: (query) =>
      query.state.error || (query.state.data && !isActive(query.state.data.status)) ? false : 700,
  });

  useEffect(() => {
    if (job?.status === 'done' && job.experiment_id != null) {
      queryClient.invalidateQueries({ queryKey: ['experiments'] });
      navigate(`/experiments/${job.experiment_id}`);
    }
  }, [job?.status, job?.experiment_id, navigate, queryClient]);

  const cancel = async () => {
    setCancelError(null);
    try {
      queryClient.setQueryData(['job', id], await api.cancelJob(id));
    } catch (err) {
      setCancelError((err as Error).message);
    }
  };

  if (error) {
    return (
      <div className="pitfall" role="alert">
        <div className="pitfall-title">进度读取失败</div>
        <div>{(error as Error).message}</div>
        <button type="button" className="btn btn-sm" onClick={onClose}>关闭</button>
      </div>
    );
  }
  if (!job) return <div className="parch-card" style={{ padding: 16, marginBottom: 20 }}>正在读取进度...</div>;
  const percent = job.total ? Math.round((100 * job.done) / job.total) : 0;
  return (
    <section className="parch-card" data-testid="job-progress" style={{ padding: '16px 20px', marginBottom: 20 }}>
      <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
        <b>{job.dataset} · {LABELS[job.status]}</b>
        <span aria-live="polite">
          {job.status === 'running' && job.model && `当前模型 ${job.model}，`}
          {job.total != null && `已完成 ${job.done} / ${job.total} 个预测步`}
        </span>
        <span style={{ marginLeft: 'auto' }}>
          {(job.status === 'queued' || job.status === 'running') && (
            <button type="button" className="btn btn-sm" onClick={cancel} disabled={job.cancel_requested}>
              {job.cancel_requested ? '正在停止...' : '取消实验'}
            </button>
          )}
          {!isActive(job.status) && (
            <button type="button" className="btn btn-sm" onClick={onClose}>关闭</button>
          )}
        </span>
      </div>
      <div
        role="progressbar"
        aria-label="实验进度"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
        style={{ marginTop: 10, height: 10, border: '1px solid var(--rule)', background: 'var(--canvas-bg)' }}
      >
        <div style={{ width: `${percent}%`, height: '100%', background: 'var(--rubric)', transition: 'width .3s' }} />
      </div>
      {job.error && <div className="pitfall" role="alert" style={{ marginTop: 10 }}>{job.error}</div>}
      {cancelError && <div className="pitfall" role="alert" style={{ marginTop: 10 }}>取消失败：{cancelError}</div>}
      {job.status === 'cancelled' && <div className="chart-note">没有保存任何结果。</div>}
      {isActive(job.status) && (
        <div className="chart-note">
          进度按预测步数计，各模型每步耗时不同。可以离开本页，到“实验记录”查看；重启后端会丢失未完成的实验。
        </div>
      )}
    </section>
  );
};

export const ActiveJobs: React.FC = () => {
  const queryClient = useQueryClient();
  const { data, error } = useQuery({
    queryKey: ['jobs'],
    queryFn: api.getJobs,
    refetchInterval: (query) => (query.state.data?.some((j) => isActive(j.status)) ? 1500 : false),
  });
  const active = (data ?? []).filter((j) => isActive(j.status));
  const doneCount = (data ?? []).filter((j) => j.status === 'done').length;
  useEffect(() => {
    if (doneCount) queryClient.invalidateQueries({ queryKey: ['experiments'] });
  }, [doneCount, queryClient]);
  if (error) return <div className="pitfall" role="alert">后台实验读取失败：{(error as Error).message}</div>;
  if (!active.length) return null;
  return (
    <section className="parch-card" data-testid="active-jobs" style={{ padding: '12px 18px', marginBottom: 20 }}>
      <b>后台实验</b>
      <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>
        {active.map((j) => (
          <li key={j.id}>
            {j.dataset}（{j.mode}，{j.models.join('、')}）· {LABELS[j.status]}
            {j.total != null && ` ${j.done} / ${j.total}`}
          </li>
        ))}
      </ul>
    </section>
  );
};
