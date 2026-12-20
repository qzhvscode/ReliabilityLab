/**
 * AI 解释：聊天窗口。对话只保存在当前页面，刷新或离开后清空。
 */
import { useMutation, useQuery } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { api } from '../../api/client';
import '../../styles/assistant.css';
import type { AssistantRequest, AssistantResponse } from '../../types/api';
import { AssistantAnswer, answerMarks } from './AssistantAnswer';

type Options = Partial<Pick<AssistantRequest, 'include_observations' | 'conclusion'>>;
type Turn = { id: number; question: string; options: Options; reply?: AssistantResponse; error?: string };

/** 与后端 history 的上限一致：12 条消息，每条 8000 字 */
const HISTORY_TURNS = 6;
const HISTORY_CHARS = 8000;

const SUGGESTIONS = [
  '哪个模型预测得最好？为什么？',
  '为什么 MAE 和 RMSE 选出的最好模型可能不同？',
  '残差检验的结果说明了什么？',
  '图 1 的曲线说明了什么？',
];

const AiAvatar = () => (
  <span className="chat-avatar" aria-hidden="true">
    <svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor">
      <path d="M12 2.5l2.1 6.2a2 2 0 0 0 1.2 1.2l6.2 2.1-6.2 2.1a2 2 0 0 0-1.2 1.2L12 21.5l-2.1-6.2a2 2 0 0 0-1.2-1.2L2.5 12l6.2-2.1a2 2 0 0 0 1.2-1.2z" />
    </svg>
  </span>
);

function Reply({ data }: { data: AssistantResponse }) {
  const [copied, setCopied] = useState(false);
  const marks = answerMarks(data);
  const unmatched = marks.filter((mark) => mark.unmatched).length;
  const weak = marks.length - unmatched;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(data.answer);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  };
  return (
    <section aria-label="解释结果">
      <AssistantAnswer data={data} />
      <div className={`chat-check ${unmatched ? 'is-bad' : ''}`}>
        {unmatched === 0 && weak === 0
          ? '✓ 数字核对：回答中的数字都能在计算结果中找到'
          : `数字核对：有 ${unmatched} 个数字在计算结果中找不到（标红），${weak} 个只是近似匹配（虚线）`}
      </div>
      {data.context_truncated && (
        <div className="chat-check">图表数据较多，本次只发送了一部分。问具体的图号、模型或失效序号会更准确。</div>
      )}
      <div className="chat-meta">
        <button type="button" onClick={() => void copy()}>{copied ? '已复制' : '复制'}</button>
        <span>
          {data.model} · {data.usage.total_tokens ?? '未返回'} token · {data.elapsed_s.toFixed(1)} 秒
        </span>
      </div>
      <details className="chat-details">
        <summary>本次发送给 DeepSeek 的内容</summary>
        <p>{data.checked.limitation}</p>
        <p>除以下结果摘要外，还发送了问题和此前最多 {HISTORY_TURNS} 轮问答。</p>
        <pre>{data.sent_context}</pre>
      </details>
    </section>
  );
}

export function AssistantPanel({ experimentId }: { experimentId: string | number }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState('');
  const [includeObservations, setIncludeObservations] = useState(false);
  const [showConclusion, setShowConclusion] = useState(false);
  const [mission, setMission] = useState('');
  const [model, setModel] = useState<'go' | 'jm' | 'mo' | 'iss'>('go');
  const scroller = useRef<HTMLDivElement>(null);
  const nextId = useRef(0);

  const config = useQuery({
    queryKey: ['assistant-status'], queryFn: api.getAssistantStatus, retry: false,
  });
  const ask = useMutation({
    mutationFn: ({ question: value, ...options }: Pick<AssistantRequest, 'question'> & Partial<AssistantRequest>) =>
      Object.keys(options).length ? api.askExperimentAssistant(experimentId, value, options) :
        api.askExperimentAssistant(experimentId, value),
  });

  useEffect(() => {
    const box = scroller.current;
    if (box) box.scrollTop = box.scrollHeight;
  }, [turns]);

  const missionInvalid = showConclusion && mission !== '' && !(Number(mission) > 0);
  const canSend = !ask.isPending && !missionInvalid;

  const send = (value: string, options: Options, previous: Turn[]) => {
    const id = nextId.current++;
    const history = previous
      .filter((turn) => turn.reply)
      .slice(-HISTORY_TURNS)
      .flatMap((turn) => [
        { role: 'user' as const, content: turn.question },
        { role: 'assistant' as const, content: turn.reply!.answer.slice(0, HISTORY_CHARS) },
      ]);
    setTurns([...previous, { id, question: value, options }]);
    const settle = (patch: Partial<Turn>) =>
      setTurns((current) => current.map((turn) => (turn.id === id ? { ...turn, ...patch } : turn)));
    ask.mutate(
      { question: value, ...options, ...(history.length ? { history } : {}) },
      { onSuccess: (reply) => settle({ reply }), onError: (error) => settle({ error: error.message }) }
    );
  };

  const submit = (value: string) => {
    if (!value.trim() || !canSend) return;
    send(
      value.trim(),
      {
        ...(includeObservations ? { include_observations: true } : {}),
        ...(showConclusion && mission
          ? { conclusion: { model, mission: Number(mission), target_reliability: 0.9 } }
          : {}),
      },
      turns
    );
    setQuestion('');
    setIncludeObservations(false);
  };

  const enabled = config.data?.configured;
  return (
    <section id="assistant-panel" className="chat-window" data-testid="assistant-panel">
      <header className="chat-header">
        <AiAvatar />
        <div className="chat-title">
          <h2>AI 解释</h2>
          <span>
            <i className={enabled ? 'chat-dot is-on' : 'chat-dot'} />
            {enabled ? `DeepSeek · ${config.data?.model}` : 'DeepSeek · 未连接'} · 实验 #{experimentId}
          </span>
        </div>
        {turns.length > 0 && (
          <button type="button" className="chat-new" disabled={ask.isPending} onClick={() => setTurns([])}>
            ＋ 新对话
          </button>
        )}
      </header>

      <div className="chat-scroll" ref={scroller}>
        {config.isLoading && <p className="chat-notice" role="status">正在检查解释助手配置…</p>}
        {config.error && <p className="chat-notice" role="alert">{config.error.message}</p>}
        {config.data && !enabled && (
          <p className="chat-notice">未配置 DeepSeek 密钥，此功能关闭。</p>
        )}
        {enabled && turns.length === 0 && (
          <div className="chat-empty">
            <AiAvatar />
            <h3>想了解这次实验的什么？</h3>
            <p>计算全部由本系统完成，AI 只负责用文字解释。</p>
            <div className="chat-suggestions">
              {SUGGESTIONS.map((text) => (
                <button key={text} type="button" disabled={!canSend} onClick={() => submit(text)}>{text}</button>
              ))}
            </div>
          </div>
        )}
        <div role="log" aria-live="polite">
          {turns.map((turn, index) => (
            <div key={turn.id} className="chat-turn">
              <div className="chat-user">
                <div>{turn.question}</div>
                {(turn.options.include_observations || turn.options.conclusion) && (
                  <small>
                    {[turn.options.include_observations && '附原始观测', turn.options.conclusion && '附结论卡']
                      .filter(Boolean)
                      .join(' · ')}
                  </small>
                )}
              </div>
              <div className="chat-ai">
                <AiAvatar />
                <div className="chat-ai-body">
                  {turn.reply && <Reply data={turn.reply} />}
                  {turn.error && (
                    <div className="chat-error">
                      <span role="alert">{turn.error}</span>
                      {index === turns.length - 1 && (
                        <button
                          type="button"
                          className="btn btn-sm"
                          disabled={ask.isPending}
                          onClick={() => send(turn.question, turn.options, turns.slice(0, -1))}
                        >
                          重试
                        </button>
                      )}
                    </div>
                  )}
                  {!turn.reply && !turn.error && (
                    <div className="chat-typing" role="status" aria-label="正在思考"><i /><i /><i /></div>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {enabled && (
        <form
          className="chat-composer"
          onSubmit={(event) => {
            event.preventDefault();
            submit(question);
          }}
        >
          {showConclusion && (
            <div className="chat-conclusion">
              <span>附上可靠性结论卡（全部观测，目标可靠度 0.9）</span>
              <label>模型{' '}
                <select aria-label="结论卡模型" value={model} onChange={(event) => setModel(event.target.value as typeof model)}>
                  <option value="go">GO</option><option value="jm">JM</option>
                  <option value="mo">MO</option><option value="iss">ISS</option>
                </select>
              </label>
              <label>任务时长{' '}
                <input type="number" min={0} step="any" value={mission} placeholder="数据单位"
                  onChange={(event) => setMission(event.target.value)} />
              </label>
            </div>
          )}
          <textarea
            aria-label="关于本实验的问题"
            rows={2}
            value={question}
            maxLength={500}
            placeholder="问一问这次实验的结果，例如：图 1 的虚线代表什么？"
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={(event) => {
              // 输入法选词时的回车不能当作发送
              if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return;
              event.preventDefault();
              submit(question);
            }}
          />
          <div className="chat-tools">
            <label className={`chat-chip ${includeObservations ? 'is-on' : ''}`}>
              <input type="checkbox" aria-label="本次允许向 DeepSeek 发送逐点原始观测" checked={includeObservations}
                onChange={(event) => setIncludeObservations(event.target.checked)} />
              发送原始观测
            </label>
            <button type="button" aria-pressed={showConclusion} className={`chat-chip ${showConclusion ? 'is-on' : ''}`}
              onClick={() => setShowConclusion(!showConclusion)}>
              附结论卡
            </button>
            <span className="chat-hint">Enter 发送，Shift + Enter 换行</span>
            <button type="submit" className="chat-send" aria-label="发送给 DeepSeek" disabled={!canSend || !question.trim()}>
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M12 19V5M5.5 11.5L12 5l6.5 6.5" />
              </svg>
            </button>
          </div>
        </form>
      )}
      <p className="chat-foot">
        问题与本实验的计算结果会发送给 DeepSeek（第三方服务）。回答由 AI 生成，可能有误。
      </p>
    </section>
  );
}
