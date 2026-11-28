import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { api } from '../../api/client';
import type { AssistantResponse } from '../../types/api';

function Answer({ data }: { data: AssistantResponse }) {
  const points = Array.from(data.answer);
  let cursor = 0;
  const values = data.checked.matches.map(match => {
    const before = points.slice(cursor, match.start).join('');
    const value = points.slice(match.start, match.end).join('');
    cursor = match.end;
    return <span key={match.start}>{before}
      {match.source == null ? (
        <strong style={{ color: 'var(--rubric)' }} title="计算结果中找不到" data-testid="assistant-unmatched">
          {value}
        </strong>
      ) : match.weak ? (
        <span title="低精度匹配，未证实" data-testid="assistant-weak">{value}（未证实）</span>
      ) : value}
    </span>;
  });
  return <section aria-label="解释结果">
    <p>有 {data.checked.n_unmatched} 个数字在计算结果中找不到，{data.checked.n_weak} 个弱匹配未证实。</p>
    <p style={{ whiteSpace: 'pre-wrap' }}>{values}{points.slice(cursor).join('')}</p>
    <p>{data.checked.limitation}</p>
    <p>模型 {data.model} · 总用量 {data.usage.total_tokens ?? '未返回'} token · 用时 {data.elapsed_s.toFixed(2)} 秒</p>
    {data.context_truncated && <p>上下文已截断。</p>}
    <details><summary>本次发送给 DeepSeek 的内容</summary>
      <pre style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{data.sent_context}</pre>
    </details>
  </section>;
}

export function AssistantPanel({ experimentId }: { experimentId: string | number }) {
  const [question, setQuestion] = useState('');
  const config = useQuery({
    queryKey: ['assistant-status'], queryFn: api.getAssistantStatus, retry: false,
  });
  const ask = useMutation({
    mutationFn: (value: string) => api.askExperimentAssistant(experimentId, value),
  });
  return <section className="chart-card" data-testid="assistant-panel">
    <h2>AI 解释</h2>
    <p>问题与本实验的计算结果会发送给 DeepSeek（第三方服务）。回答由 AI 生成，可能有误。</p>
    <p>计算全部由本系统完成，AI 只负责用文字解释。</p>
    {config.isLoading && <p role="status">正在检查解释助手配置…</p>}
    {config.error && <p role="alert">{config.error.message}</p>}
    {config.data && !config.data.configured && <p>未配置 DeepSeek 密钥，此功能关闭。</p>}
    {config.data?.configured && <form onSubmit={event => {
      event.preventDefault();
      if (question.trim()) ask.mutate(question);
    }}>
      <label>关于本实验的问题{' '}
        <textarea value={question} maxLength={500} required
          onChange={event => setQuestion(event.target.value)} />
      </label>{' '}
      <button className="btn btn-primary" disabled={ask.isPending || !question.trim()} type="submit">
        {ask.isPending ? '正在请求…' : '发送给 DeepSeek'}
      </button>
    </form>}
    {ask.error && <p role="alert">{ask.error.message}</p>}
    {ask.data && <Answer data={ask.data} />}
  </section>;
}
