import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { useLocation } from 'react-router-dom';
import { renderWithProviders } from './test-utils';
import { GLYPHS } from '../components/splash/glyphs';
import { orderStrokes, layoutHandwriting } from '../components/splash/handwriting';
import { RLAB_LOGO_LIGHT } from '../components/splash/logo';
import { RlabMark } from '../components/layout/RlabMark';

const renderer = vi.hoisted(() => ({
  create: vi.fn(),
  frame: vi.fn(() => ({ background: 1, reveal: 0, done: false })),
  frameReduced: vi.fn(() => ({ background: 1, reveal: 0, done: false })),
}));

vi.mock('../components/splash/renderer', () => ({
  createSplashRenderer: renderer.create,
}));

import { WorkbenchTransitionSplash, INTRO_ENTRY_CLASS } from '../components/splash/WorkbenchTransitionSplash';

const xs = (stroke: number[]) => stroke.filter((_, i) => i % 2 === 0);

describe('T8.6 手写笔画顺序', () => {
  it('单词内连成一笔，i 的点和 t 的横在单词写完后补上', () => {
    const strokes = orderStrokes(['it']);
    // i 的主体和 t 的主体首尾相接，连成一笔；之后依次是 i 的点、t 的横
    expect(strokes).toHaveLength(3);
    const [body, dot, bar] = strokes;
    expect(body.length).toBe(GLYPHS.i.s[0].length + GLYPHS.t.s[0].length - 2);
    expect(dot).toHaveLength(GLYPHS.i.s[1].length);
    expect(bar).toHaveLength(GLYPHS.t.s[1].length);
    // 点在 i 的范围里，横在 t 的范围里
    const iRight = Math.max(...xs(body).slice(0, GLYPHS.i.s[0].length / 2));
    expect(Math.max(...xs(dot))).toBeLessThan(iRight + 1);
    expect(Math.min(...xs(bar))).toBeGreaterThan(Math.min(...xs(dot)));
  });

  it('两个单词之间提笔，不会连成一笔', () => {
    const one = orderStrokes(['Welcome']).length;
    const two = orderStrokes(['Welcome ReliabilityLab']).length;
    const second = orderStrokes(['ReliabilityLab']).length;
    expect(two).toBe(one + second);
  });

  it('排版后居中且笔迹总长为正', () => {
    const writing = layoutHandwriting(['Welcome ReliabilityLab'], 1440, 810);
    expect(writing.total).toBeGreaterThan(0);
    expect(writing.left).toBeGreaterThan(0);
    expect(writing.right).toBeLessThan(1440);
    expect(Math.abs((writing.left + writing.right) / 2 - 720)).toBeLessThan(1);
    // 每一笔开始的位置严格递增
    const starts = writing.strokes.map((s) => s.start);
    expect(starts).toEqual([...starts].sort((a, b) => a - b));
  });
});

describe('T8.6 导航静态 Logo', () => {
  it('浅色版把深色线条换成墨色，菱形换成朱砂色', () => {
    const colors = Object.fromEntries(RLAB_LOGO_LIGHT.map((p) => [p.id, p.color]));
    expect(colors['brace-left']).toBe('#2B2623');
    expect(colors['jm-stair-ink']).toBe('#2B2623');
    expect(colors.diamond).toBe('#C84B31');
    expect(colors['r-body']).toBe('#C84B31');
    const { container } = render(<RlabMark />);
    expect(container.querySelectorAll('path')).toHaveLength(6);
  });
});

describe('T8.6 进入工作台过渡动画', () => {
  beforeEach(() => {
    renderer.create.mockReset();
    renderer.create.mockReturnValue({
      resize: vi.fn(),
      frame: renderer.frame,
      frameReduced: renderer.frameReduced,
      dispose: vi.fn(),
    });
    document.documentElement.classList.add(INTRO_ENTRY_CLASS);
  });

  afterEach(() => {
    document.documentElement.classList.remove(INTRO_ENTRY_CLASS);
    document.documentElement.style.overflow = '';
  });

  it('播放期间锁住滚动，按 Esc 跳过后卸载并恢复滚动', async () => {
    const onFinish = vi.fn();
    render(<WorkbenchTransitionSplash onFinish={onFinish} />);
    expect(screen.getByTestId('workbench-splash')).toBeInTheDocument();
    expect(document.documentElement.style.overflow).toBe('hidden');
    expect(document.documentElement).not.toHaveClass(INTRO_ENTRY_CLASS);
    await waitFor(() => expect(renderer.frame).toHaveBeenCalled());
    expect(onFinish).not.toHaveBeenCalled();

    fireEvent.keyDown(window, { key: 'Escape' });
    await waitFor(() => expect(onFinish).toHaveBeenCalledTimes(1));
    expect(document.documentElement.style.overflow).toBe('');
  });

  it('点 Skip 也能跳过', async () => {
    const onFinish = vi.fn();
    render(<WorkbenchTransitionSplash onFinish={onFinish} />);
    fireEvent.click(screen.getByRole('button', { name: '跳过过渡动画' }));
    await waitFor(() => expect(onFinish).toHaveBeenCalledTimes(1));
  });

  it('动画播完自动结束', async () => {
    renderer.frame.mockReturnValueOnce({ background: 0, reveal: 1, done: true });
    const onFinish = vi.fn();
    render(<WorkbenchTransitionSplash onFinish={onFinish} />);
    await waitFor(() => expect(onFinish).toHaveBeenCalledTimes(1));
  });

  it('浏览器画不了时直接进入工作台', () => {
    renderer.create.mockImplementation(() => {
      throw new Error('浏览器不支持 Canvas 2D');
    });
    const onFinish = vi.fn();
    render(<WorkbenchTransitionSplash onFinish={onFinish} />);
    expect(onFinish).toHaveBeenCalledTimes(1);
    expect(document.documentElement.style.overflow).toBe('');
  });

  it('系统要求减弱动效时走极简版本', async () => {
    const original = window.matchMedia;
    window.matchMedia = vi.fn().mockImplementation((query: string) => ({
      matches: query.includes('reduce'),
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })) as unknown as typeof window.matchMedia;
    try {
      render(<WorkbenchTransitionSplash onFinish={vi.fn()} />);
      await waitFor(() => expect(renderer.frameReduced).toHaveBeenCalled());
    } finally {
      window.matchMedia = original;
    }
  });
});

describe('T8.6 只有从介绍页进入才播放', () => {
  const Where: React.FC = () => <output data-testid="where">{useLocation().search}</output>;

  it('普通打开工作台不出现遮罩', async () => {
    const { App } = await import('../App');
    renderWithProviders(<App />, { initialEntries: ['/questions'] });
    expect(screen.queryByTestId('workbench-splash')).not.toBeInTheDocument();
  });

  it('带 from=intro 时播放一次，并从地址里去掉这个参数', async () => {
    const { App } = await import('../App');
    renderWithProviders(
      <>
        <App />
        <Where />
      </>,
      { initialEntries: ['/questions?from=intro'] },
    );
    expect(screen.getByTestId('workbench-splash')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent(/^$/));
    fireEvent.keyDown(window, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByTestId('workbench-splash')).not.toBeInTheDocument());
  });
});
