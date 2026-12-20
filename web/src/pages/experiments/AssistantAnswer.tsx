/**
 * AI 回答的显示：常用 Markdown（标题、列表、加粗、行内代码）+ 数字核对标记。
 * 内容只作为文本节点渲染，不解析 HTML。
 */
import type { ReactNode } from 'react';
import type { AssistantResponse } from '../../types/api';

type Mark = { start: number; end: number; unmatched: boolean };
type Span = { start: number; end: number };

const INLINE = /\*\*(.+?)\*\*|`([^`]+)`/g;

/** 需要标记的数字。列表序号（行首的“1.”）不是结果中的数值，不参与标记和计数。 */
export function answerMarks(data: AssistantResponse): Mark[] {
  // 后端按字符（码点）计位置，JS 字符串按 UTF-16 单元计，表情等字符会错位
  const offsets: number[] = [];
  let unit = 0;
  for (const char of data.answer) {
    offsets.push(unit);
    unit += char.length;
  }
  offsets.push(unit);
  const numerals = new Set(
    Array.from(data.answer.matchAll(/^(\s*)\d+[.、)]\s/gm), (found) => found.index + found[1].length)
  );
  return data.checked.matches
    .filter((m) => (m.source == null || m.weak) && !numerals.has(offsets[m.start]))
    .map((m) => ({ start: offsets[m.start], end: offsets[m.end], unmatched: m.source == null }));
}

export function AssistantAnswer({ data }: { data: AssistantResponse }) {
  const text = data.answer;
  const marks = answerMarks(data);

  const plain = ({ start, end }: Span): ReactNode[] => {
    const out: ReactNode[] = [];
    let cursor = start;
    for (const mark of marks) {
      if (mark.start < cursor || mark.end > end) continue;
      out.push(text.slice(cursor, mark.start));
      const value = text.slice(mark.start, mark.end);
      out.push(
        mark.unmatched ? (
          <mark key={mark.start} className="chat-unmatched" title="计算结果中找不到" data-testid="assistant-unmatched">
            {value}
          </mark>
        ) : (
          <span key={mark.start} className="chat-weak" title="低精度匹配，未证实" data-testid="assistant-weak">
            {value}
          </span>
        )
      );
      cursor = mark.end;
    }
    out.push(text.slice(cursor, end));
    return out;
  };

  const inline = ({ start, end }: Span): ReactNode[] => {
    const out: ReactNode[] = [];
    let cursor = start;
    for (const found of text.slice(start, end).matchAll(INLINE)) {
      const at = start + found.index;
      out.push(...plain({ start: cursor, end: at }));
      const pad = found[1] === undefined ? 1 : 2;
      const inner = plain({ start: at + pad, end: at + found[0].length - pad });
      out.push(pad === 2 ? <strong key={`b${at}`}>{inner}</strong> : <code key={`c${at}`}>{inner}</code>);
      cursor = at + found[0].length;
    }
    out.push(...plain({ start: cursor, end }));
    return out;
  };

  const blocks: ReactNode[] = [];
  let items: { ordered: boolean; first: number; nodes: ReactNode[] } | null = null;
  const flush = () => {
    if (!items) return;
    const { ordered, first, nodes } = items;
    blocks.push(
      ordered ? <ol key={blocks.length} start={first}>{nodes}</ol> : <ul key={blocks.length}>{nodes}</ul>
    );
    items = null;
  };
  let position = 0;
  for (const line of text.split('\n')) {
    const span = { start: position, end: position + line.length };
    position = span.end + 1;
    const bullet = /^\s*(?:[-*•]|(\d+)[.、)])\s+/.exec(line);
    const heading = /^#{1,6}\s+/.exec(line);
    if (bullet) {
      const ordered = bullet[1] !== undefined;
      if (!items || items.ordered !== ordered) {
        flush();
        items = { ordered, first: ordered ? Number(bullet[1]) : 1, nodes: [] };
      }
      items.nodes.push(<li key={span.start}>{inline({ start: span.start + bullet[0].length, end: span.end })}</li>);
      continue;
    }
    if (!line.trim()) {
      // 列表项之间常有空行，遇到下一段正文再收尾
      continue;
    }
    flush();
    blocks.push(
      heading ? (
        <h4 key={blocks.length}>{inline({ start: span.start + heading[0].length, end: span.end })}</h4>
      ) : (
        <p key={blocks.length}>{inline(span)}</p>
      )
    );
  }
  flush();
  return <div className="chat-answer">{blocks}</div>;
}
