/**
 * 过渡动画的画布绘制。只负责画面，不碰页面状态：每帧返回黑幕透明度、
 * 工作台显现进度，以及动画是否结束，由组件去应用。
 */

import { layoutHandwriting, type Handwriting } from './handwriting';
import { RLAB_LOGO } from './logo';

export interface SplashTheme {
  /** 光轨渐变色，按顺序排列 */
  stops: string[];
  /** 径向光晕颜色 */
  bloom: string;
}

/** 单位都是秒 */
export interface SplashTiming {
  darken: number;
  write: number;
  hold: number;
  fade: number;
  trace: number;
  charge: number;
  warp: number;
  /** 穿屏开始后多久黑幕开始淡出 */
  bgFadeAt: number;
  bgFade: number;
  /** 减弱动效时的总时长 */
  reduced: number;
}

export interface SplashOptions {
  lines: string[];
  theme: SplashTheme;
  timing: SplashTiming;
  echoLayers: number;
}

export interface SplashFrame {
  /** 黑幕不透明度 */
  background: number;
  /** 工作台显现进度 0..1 */
  reveal: number;
  done: boolean;
}

export interface SplashRenderer {
  resize(width: number, height: number, dpr: number): void;
  frame(t: number, now: number): SplashFrame;
  frameReduced(t: number): SplashFrame;
  dispose(): void;
}

/** 回声层画在低分辨率画布上再放大，靠放大产生模糊；Canvas 的 blur 滤镜在不少显卡上会卡顿数秒 */
const ECHO_SHARP = 0.6;
const ECHO_SOFT = 0.1;

const clamp = (v: number, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, v));
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const easeOut = (t: number) => 1 - Math.pow(1 - t, 3);

export function cubicBezier(x1: number, y1: number, x2: number, y2: number): (x: number) => number {
  const f = (t: number, a: number, b: number) => 3 * a * t * (1 - t) ** 2 + 3 * b * t * t * (1 - t) + t ** 3;
  return (x) => {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    let lo = 0;
    let hi = 1;
    let t = x;
    for (let i = 0; i < 24; i++) {
      t = (lo + hi) / 2;
      if (f(t, x1, x2) < x) lo = t;
      else hi = t;
    }
    return f(t, y1, y2);
  };
}

export const EASE = cubicBezier(0.4, 0, 0.2, 1);

function rgba(hex: string, alpha: number): string {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${alpha})`;
}

type Paint = string | CanvasGradient;

interface TraceOptions {
  paint?: Paint;
  alpha?: number;
  core?: boolean;
  tips?: boolean;
  dx?: number;
  widthScale?: number;
  /** 只画一层实线，不带辉晕（回声层放大后自然发虚，不需要） */
  plain?: boolean;
}

export function createSplashRenderer(canvas: HTMLCanvasElement, options: SplashOptions): SplashRenderer {
  const echo = document.createElement('canvas');
  const mainContext = canvas.getContext('2d');
  const echoContext = echo.getContext('2d');
  if (!mainContext || !echoContext || typeof Path2D === 'undefined') throw new Error('浏览器不支持 Canvas 2D');
  const ctx: CanvasRenderingContext2D = mainContext;
  const ectx: CanvasRenderingContext2D = echoContext;
  const { theme, timing } = options;

  // 用隐藏的 SVG 路径量出每条勾勒线的长度和笔尖位置
  const svgNS = 'http://www.w3.org/2000/svg';
  const measure = document.createElementNS(svgNS, 'svg');
  measure.setAttribute('viewBox', RLAB_LOGO.viewBox);
  measure.setAttribute('aria-hidden', 'true');
  measure.style.cssText = 'position:absolute;width:0;height:0;overflow:hidden';
  document.body.appendChild(measure);
  const traces = RLAB_LOGO.tracePaths.map((p) => {
    const el = document.createElementNS(svgNS, 'path');
    el.setAttribute('d', p.d);
    measure.appendChild(el);
    return { ...p, el, length: el.getTotalLength(), path: new Path2D(p.d) };
  });
  const solids = RLAB_LOGO.solidDarkPaths.map((p) => ({ ...p, path: new Path2D(p.d) }));
  const allDone = traces.map(() => 1);

  let W = 1;
  let H = 1;
  let DPR = 1;
  /** 回声画布当前每个 CSS 像素对应几个画布像素 */
  let echoRatio = ECHO_SHARP;
  const ratio = (c: CanvasRenderingContext2D) => (c === ectx ? echoRatio : DPR);
  let logoK = 1;
  let writing: Handwriting = layoutHandwriting(options.lines, W, H);

  function gradient(c: CanvasRenderingContext2D, ax: number, ay: number, bx: number, by: number): CanvasGradient {
    const g = c.createLinearGradient(ax, ay, bx, by);
    theme.stops.forEach((s, i) => g.addColorStop(i / (theme.stops.length - 1), s));
    return g;
  }

  /** 白色星芒笔尖 */
  function penTip(c: CanvasRenderingContext2D, x: number, y: number, size: number, time: number) {
    c.save();
    c.globalCompositeOperation = 'lighter';
    const halo = c.createRadialGradient(x, y, 0, x, y, size * 7);
    halo.addColorStop(0, 'rgba(255,255,255,0.95)');
    halo.addColorStop(0.18, rgba(theme.stops[0], 0.7));
    halo.addColorStop(0.5, rgba(theme.bloom, 0.18));
    halo.addColorStop(1, 'rgba(0,0,0,0)');
    c.fillStyle = halo;
    c.beginPath();
    c.arc(x, y, size * 7, 0, Math.PI * 2);
    c.fill();
    c.strokeStyle = 'rgba(255,255,255,0.8)';
    c.lineWidth = 1;
    const a = time * 2.2;
    const r = size * 10;
    for (const rot of [a, a + Math.PI / 2]) {
      c.beginPath();
      c.moveTo(x - Math.cos(rot) * r, y - Math.sin(rot) * r);
      c.lineTo(x + Math.cos(rot) * r, y + Math.sin(rot) * r);
      c.stroke();
    }
    c.fillStyle = '#fff';
    c.beginPath();
    c.arc(x, y, size * 1.1, 0, Math.PI * 2);
    c.fill();
    c.restore();
  }

  /** 三层光轨：宽辉晕 + 饱和霓虹 + 白色灯芯 */
  function glowStroke(c: CanvasRenderingContext2D, path: Path2D, width: number, paint: Paint, alpha = 1, core = true, plain = false) {
    c.save();
    c.globalCompositeOperation = 'lighter';
    c.lineCap = 'round';
    c.lineJoin = 'round';
    c.strokeStyle = paint;
    const layers = plain
      ? [[1.6, 1]]
      : [
          [5.5, 0.07],
          [2.6, 0.22],
          [1, 1],
        ];
    for (const [w, a] of layers) {
      c.globalAlpha = a * alpha;
      c.lineWidth = width * w;
      c.stroke(path);
    }
    if (core) {
      c.globalAlpha = 0.9 * alpha;
      c.strokeStyle = '#fff';
      c.lineWidth = width * 0.33;
      c.stroke(path);
    }
    c.restore();
  }

  /** 阶段一：连笔书写，笔尖跟着笔迹走 */
  function drawWriting(T: number, time: number) {
    const done = clamp(T / timing.write);
    const fade = clamp((T - timing.write - timing.hold) / timing.fade);
    if (fade >= 1) return;
    const reach = done * writing.total;
    const path = new Path2D();
    let tip: [number, number] | null = null;
    for (const s of writing.strokes) {
      if (reach <= s.start) break;
      const local = reach - s.start;
      const n = s.lengths.length;
      path.moveTo(s.points[0], s.points[1]);
      let i = 1;
      for (; i < n && s.lengths[i] <= local; i++) path.lineTo(s.points[2 * i], s.points[2 * i + 1]);
      if (i < n) {
        const f = (local - s.lengths[i - 1]) / (s.lengths[i] - s.lengths[i - 1]);
        const x = lerp(s.points[2 * i - 2], s.points[2 * i], f);
        const y = lerp(s.points[2 * i - 1], s.points[2 * i + 1], f);
        path.lineTo(x, y);
        tip = [x, y];
      }
    }
    ctx.save();
    if (fade > 0) {
      // 收束：向中心收拢，光轨变粗变淡
      const s = 1 - 0.06 * fade;
      ctx.translate(W / 2, H / 2);
      ctx.scale(s, s);
      ctx.translate(-W / 2, -H / 2);
    }
    glowStroke(ctx, path, writing.lineWidth * (1 + 0.8 * fade), gradient(ctx, writing.left, 0, writing.right, 0), 1 - easeOut(fade), fade < 0.5);
    ctx.restore();
    if (tip && done < 1) penTip(ctx, tip[0], tip[1], writing.lineWidth * 1.1, time);
  }

  function setLogo(c: CanvasRenderingContext2D, scale = 1, dx = 0) {
    const k = logoK * scale;
    const q = ratio(c);
    c.setTransform(q * k, 0, 0, q * k, q * (W / 2 - 120 * k + dx), q * (H / 2 - 120 * k));
  }

  function drawTrace(c: CanvasRenderingContext2D, scale: number, progress: number[], time: number, opts: TraceOptions = {}) {
    setLogo(c, scale, opts.dx ?? 0);
    const paint = opts.paint ?? gradient(c, 20, 40, 220, 200);
    const tips: [number, number][] = [];
    traces.forEach((p, i) => {
      const q = progress[i];
      if (q <= 0) return;
      c.save();
      if (q < 1) c.setLineDash([q * p.length, p.length + 1]);
      glowStroke(c, p.path, p.width * (opts.widthScale ?? 1), paint, opts.alpha ?? 1, opts.core ?? true, opts.plain ?? false);
      c.restore();
      if (q < 1 && opts.tips !== false) {
        const pt = p.el.getPointAtLength(q * p.length);
        const k = logoK * scale;
        tips.push([W / 2 + (pt.x - 120) * k, H / 2 + (pt.y - 120) * k]);
      }
    });
    c.setTransform(ratio(c), 0, 0, ratio(c), 0, 0);
    for (const [x, y] of tips) penTip(c, x, y, 2.4 * logoK, time + x);
  }

  function drawSolid(c: CanvasRenderingContext2D, scale: number, alpha: number, glow: number) {
    setLogo(c, scale);
    c.save();
    c.globalAlpha = alpha;
    c.shadowColor = rgba(theme.stops[0], 0.9);
    c.shadowBlur = glow * 30 * DPR;
    c.lineCap = 'round';
    c.lineJoin = 'round';
    for (const p of solids) {
      if (p.type === 'fill') {
        c.fillStyle = p.color;
        c.fill(p.path, p.fillRule ?? 'nonzero');
      } else {
        c.strokeStyle = p.color;
        c.lineWidth = p.width ?? 4;
        c.stroke(p.path);
      }
    }
    c.restore();
    c.setTransform(DPR, 0, 0, DPR, 0, 0);
  }

  function bloom(intensity: number, scale = 1) {
    if (intensity <= 0) return;
    const r = 240 * logoK * 1.15 * scale;
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    const g = ctx.createRadialGradient(W / 2, H / 2, 0, W / 2, H / 2, r);
    g.addColorStop(0, rgba(theme.bloom, 0.42 * intensity));
    g.addColorStop(0.45, rgba(theme.bloom, 0.12 * intensity));
    g.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);
    ctx.restore();
  }

  /** 阶段四：同心回声轮廓错峰放大，带色散、模糊和衰减；keep 随黑幕淡出变小，免得在米色工作台上留下灰雾 */
  function drawEchoes(t4: number, time: number, keep: number) {
    const split = ['#ff4d6d', '#6dffb2', '#5aa8ff'];
    for (let k = 0; k < options.echoLayers; k++) {
      const local = clamp((t4 - k * 0.06) / 0.72);
      if (local <= 0 || local >= 1) continue;
      const scale = 1.03 + 3.47 * Math.pow(local, 2.2);
      const alpha = Math.pow(1 - local, 1.25) * (1 - k * 0.12) * keep * keep;
      if (alpha <= 0.001) continue;
      // 越往外越模糊：画布分辨率从 ECHO_SHARP 降到 ECHO_SOFT
      echoRatio = lerp(ECHO_SHARP, ECHO_SOFT, Math.sqrt(local));
      ectx.setTransform(1, 0, 0, 1, 0, 0);
      ectx.clearRect(0, 0, echo.width, echo.height);
      const offset = 2 + 14 * local;
      split.forEach((color, i) => {
        drawTrace(ectx, scale, allDone, time, { paint: color, alpha: 0.55, core: false, tips: false, dx: (i - 1) * offset, widthScale: 1 + local, plain: true });
      });
      drawTrace(ectx, scale, allDone, time, { alpha: 0.8, tips: false, widthScale: 1 + local * 0.6, plain: true });
      ctx.save();
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.globalCompositeOperation = 'lighter';
      ctx.globalAlpha = alpha;
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(echo, 0, 0, Math.ceil(W * echoRatio), Math.ceil(H * echoRatio), 0, 0, canvas.width, canvas.height);
      ctx.restore();
    }
  }

  function clear() {
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    ctx.clearRect(0, 0, W, H);
  }

  return {
    resize(width, height, dpr) {
      W = width;
      H = height;
      DPR = dpr;
      canvas.width = Math.round(W * DPR);
      canvas.height = Math.round(H * DPR);
      echo.width = Math.ceil(W * ECHO_SHARP);
      echo.height = Math.ceil(H * ECHO_SHARP);
      logoK = (Math.min(W, H) * 0.46) / 240;
      writing = layoutHandwriting(options.lines, W, H);
    },

    frame(t, now) {
      clear();
      if (t < timing.darken) return { background: EASE(t / timing.darken), reveal: 0, done: false };
      const T = t - timing.darken;
      const p1 = timing.write + timing.hold + timing.fade;
      if (T < p1) drawWriting(T, now);

      const t2 = T - p1;
      if (t2 >= 0 && t2 < timing.trace) {
        const u = t2 / timing.trace;
        drawTrace(ctx, 1, traces.map((p) => EASE(clamp((u - p.delay) / p.duration))), now);
      }

      const t3 = t2 - timing.trace;
      if (t3 >= 0 && t3 < timing.charge) {
        const v = t3 / timing.charge;
        // 呼吸：先收到 0.96，再胀到 1.03 并停在峰值
        const scale = v < 0.25 ? lerp(1, 0.96, easeOut(v / 0.25)) : v < 0.7 ? lerp(0.96, 1.03, EASE((v - 0.25) / 0.45)) : 1.03;
        const fill = EASE(clamp(v / 0.5));
        const peak = clamp(v / 0.7);
        bloom(peak, scale);
        drawTrace(ctx, scale, allDone, now, { alpha: 1 - 0.35 * fill, core: fill < 0.6, widthScale: 1 + 0.4 * peak });
        drawSolid(ctx, scale, fill, 0.35 + 0.65 * peak);
      }

      const t4 = t3 - timing.charge;
      if (t4 < 0) return { background: 1, reveal: 0, done: false };
      bloom(1 - clamp(t4 / 0.5), 1.03 + t4);
      const solid = 1 - clamp(t4 / 0.18);
      if (solid > 0) drawSolid(ctx, 1.03, solid, 1);
      drawTrace(ctx, 1.03, allDone, now, { alpha: 1 - clamp(t4 / 0.35), tips: false });
      const reveal = EASE(clamp((t4 - timing.bgFadeAt) / timing.bgFade));
      drawEchoes(t4, now, 1 - reveal);
      return { background: 1 - reveal, reveal, done: t4 >= timing.warp };
    },

    frameReduced(t) {
      // 减弱动效：黑幕里 Logo 淡入淡出，然后进入工作台
      clear();
      const u = clamp(t / timing.reduced);
      drawSolid(ctx, 1, clamp(u / 0.3) * (1 - clamp((u - 0.55) / 0.25)), 0.4);
      const reveal = clamp((u - 0.7) / 0.3);
      return { background: 1 - reveal, reveal, done: u >= 1 };
    },

    dispose() {
      measure.remove();
    },
  };
}
