/**
 * 从介绍页进入工作台时的全屏过渡动画：
 * 连笔手写 Welcome ReliabilityLab → 勾勒 Logo → 实体充能 → 回声穿屏，黑幕淡出后露出工作台。
 * 工作台页面在动画下面已经挂载并开始加载数据，结束时直接卸载遮罩。
 * Esc、空格或右下角 Skip 可跳过；系统要求减弱动效时只做 0.5 秒的 Logo 淡入淡出。
 */

import React, { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { createSplashRenderer, type SplashRenderer, type SplashTheme, type SplashTiming } from './renderer';
import '../../styles/splash.css';

/* ======================= 配置：录屏节奏都在这里调 ======================= */
const THEMES: Record<'neon' | 'cinnabar', SplashTheme> = {
  // 彩虹霓虹
  neon: { stops: ['#FFE599', '#7FFFD4', '#66B2FF', '#C084FC', '#FF8DA1'], bloom: '#7C9DFF' },
  // 朱砂暖金
  cinnabar: { stops: ['#FFE599', '#F59E0B', '#E05A47', '#C84B31', '#9E2A2B'], bloom: '#E8743B' },
};

export const SPLASH_CONFIG = {
  /** 其他可选：['Welcome', 'ReliabilityLab']（双行）、['ReliabilityLab']（仅名称） */
  lines: ['Welcome ReliabilityLab'],
  theme: THEMES.neon,
  timing: {
    darken: 0, // 介绍页点击后已经压暗 250 ms，这里直接从黑屏开始
    write: 1.25, // 阶段一：书写
    hold: 0.25, // 写完停留
    fade: 0.3, // 收束淡出
    trace: 1.2, // 阶段二：勾勒 Logo
    charge: 1.0, // 阶段三：实体化充能
    warp: 1.2, // 阶段四：回声穿屏
    bgFadeAt: 0.55, // 穿屏开始后多久黑幕开始淡出
    bgFade: 0.45, // 黑幕淡出时长
    reduced: 0.5, // 减弱动效时的总时长
  } satisfies SplashTiming,
  echoLayers: 5,
  /** 多久后显示 Skip，秒 */
  skipHintAfter: 0.6,
  /** 跳过时遮罩收起的时长，秒 */
  skipFade: 0.2,
};

/** index.html 在地址带 from=intro 时给 html 加上的类：页面加载期间保持黑屏 */
export const INTRO_ENTRY_CLASS = 'rl-intro-entry';

interface Props {
  onFinish: () => void;
}

export const WorkbenchTransitionSplash: React.FC<Props> = ({ onFinish }) => {
  const overlayRef = useRef<HTMLDivElement>(null);
  const backgroundRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const skipRef = useRef<HTMLButtonElement>(null);
  const finishRef = useRef(onFinish);
  finishRef.current = onFinish;

  useEffect(() => {
    const overlay = overlayRef.current;
    const background = backgroundRef.current;
    const canvas = canvasRef.current;
    const skipButton = skipRef.current;
    if (!overlay || !background || !canvas || !skipButton) return;
    const html = document.documentElement;
    const app = document.getElementById('root');
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
    const previousOverflow = html.style.overflow;

    let shown = 0;
    const reveal = (f: number) => {
      shown = f;
      if (!app) return;
      app.style.opacity = String(f);
      app.style.transform = f >= 1 ? '' : `scale(${0.97 + 0.03 * f})`;
    };
    const restore = () => {
      html.style.overflow = previousOverflow;
      html.classList.remove(INTRO_ENTRY_CLASS);
      if (app) {
        app.style.opacity = '';
        app.style.transform = '';
        app.style.transformOrigin = '';
      }
    };

    html.style.overflow = 'hidden';
    if (app) app.style.transformOrigin = '50% 40vh';
    reveal(0);
    html.classList.remove(INTRO_ENTRY_CLASS); // 遮罩已经盖住，黑底交给它

    let finished = false;
    let frameId = 0;
    const finish = () => {
      if (finished) return;
      finished = true;
      cancelAnimationFrame(frameId);
      restore();
      finishRef.current();
    };

    let renderer: SplashRenderer;
    try {
      renderer = createSplashRenderer(canvas, SPLASH_CONFIG);
    } catch {
      // 浏览器画不了就不播，直接进入工作台
      finish();
      return;
    }
    const resize = () => renderer.resize(window.innerWidth, window.innerHeight, window.devicePixelRatio || 1);
    resize();

    let t = 0;
    let last = performance.now();
    let skipAt: number | null = null;
    const skip = () => {
      if (skipAt === null) skipAt = t;
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape' || event.key === ' ') {
        event.preventDefault();
        skip();
      }
    };

    const loop = (now: number) => {
      // 按真实时间推进，帧率低时也是约 5 秒；只把切到后台这类长停顿截短
      const dt = Math.min(0.25, Math.max(0, (now - last) / 1000));
      last = now;
      t += dt;
      if (t > SPLASH_CONFIG.skipHintAfter) skipButton.classList.add('is-visible');
      let done: boolean;
      try {
        if (skipAt !== null) {
          const f = Math.min(1, (t - skipAt) / SPLASH_CONFIG.skipFade);
          overlay.style.opacity = String(1 - f);
          reveal(Math.max(f, shown));
          done = f >= 1;
        } else {
          const frame = reduce ? renderer.frameReduced(t) : renderer.frame(t, now / 1000);
          background.style.opacity = String(frame.background);
          reveal(frame.reveal);
          done = frame.done;
        }
      } catch {
        done = true;
      }
      if (done) finish();
      else frameId = requestAnimationFrame(loop);
    };
    frameId = requestAnimationFrame(loop);

    skipButton.addEventListener('click', skip);
    window.addEventListener('keydown', onKey);
    window.addEventListener('resize', resize);
    return () => {
      cancelAnimationFrame(frameId);
      skipButton.removeEventListener('click', skip);
      window.removeEventListener('keydown', onKey);
      window.removeEventListener('resize', resize);
      renderer.dispose();
      if (!finished) restore();
    };
  }, []);

  return createPortal(
    <div ref={overlayRef} className="rl-splash" data-testid="workbench-splash">
      <div ref={backgroundRef} className="rl-splash-bg" />
      <canvas ref={canvasRef} className="rl-splash-canvas" aria-hidden="true" />
      <button ref={skipRef} type="button" className="rl-splash-skip" aria-label="跳过过渡动画">
        Skip ›
      </button>
    </div>,
    document.body,
  );
};
