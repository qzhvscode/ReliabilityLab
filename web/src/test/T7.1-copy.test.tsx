import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { Term, TERMS } from '../components/common/Term';

const pages = import.meta.glob('../pages/**/*.tsx', { query: '?raw', import: 'default', eager: true }) as Record<string, string>;

describe('T7.1 界面文案', () => {
  it('页面里没有前端自拟的结论和错误的指标名', () => {
    const banned = ['累积相对误差', '均方预测误差', '正常收敛', '未收敛或优化停机', '满足随机独立性', '完整的条件预测概率分布', '标准可靠性假设', '呈扩散或上升分布', '严格层 (comparable)'];
    expect(Object.keys(pages).length).toBeGreaterThan(5);
    for (const [file, source] of Object.entries(pages)) {
      for (const text of banned) expect(source, `${file}: ${text}`).not.toContain(text);
    }
  });

  it('术语说明放在属性里，可以聚焦', () => {
    render(<Term k="plr" />);
    const tip = screen.getByRole('note');
    expect(tip).toHaveAttribute('aria-label', TERMS.plr);
    expect(tip).toHaveAttribute('tabindex', '0');
    expect(tip).toHaveTextContent('');
  });
});
