import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import { FindingsPanel } from './Findings';

export const InsightsBlock: React.FC<{ kind: 'dataset' | 'experiment' | 'health'; id: string; topics?: string[]; title?: string }> = ({ kind, id, topics, title }) => {
  const { data, error, isLoading } = useQuery({
    queryKey: ['insights', kind, id],
    queryFn: () =>
      kind === 'dataset' ? api.getDatasetInsights(id) : kind === 'health' ? api.getDatasetHealth(id) : api.getExperimentInsights(id),
    enabled: Boolean(id),
  });
  if (isLoading) return <div className="parch-card" style={{ padding: 16, marginBottom: 24 }}>正在生成解读...</div>;
  if (error) {
    return (
      <div className="pitfall" role="alert">
        <div className="pitfall-title">解读读取失败</div>
        <div>{(error as Error).message}</div>
      </div>
    );
  }
  const findings = (data?.findings ?? []).filter((f) => !topics || topics.includes(f.topic));
  return <FindingsPanel findings={findings} title={title} />;
};
