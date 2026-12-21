/**
 * 把一行行文字排成连笔书写的笔画：每个单词内首尾相接的笔画连成一笔，
 * i、j 的点和 t 的横留到整个单词写完后再提笔补上，和手写的顺序一致。
 */

import { GLYPHS } from './glyphs';

/** 相邻两笔的端点距离小于这个值（字体单位）就当作没有提笔 */
const JOIN_DISTANCE = 40;
/** 原字体里 i、j 的点只是一小撇，放大一些才看得清 */
const DOT_SCALE = 1.9;
const LINE_GAP = 1050;

/** 按书写顺序排好的笔画，字体单位，y 轴向上，每行已水平居中 */
export function orderStrokes(lines: string[]): number[][] {
  const strokes: number[][] = [];
  lines.forEach((line, row) => {
    const baseY = -row * LINE_GAP;
    const lineStrokes: number[][] = [];
    let x = 0;
    for (const word of line.split(' ')) {
      if (!word) continue;
      const main: number[][] = [];
      const later: number[][] = [];
      for (const char of word) {
        const glyph = GLYPHS[char];
        if (!glyph) continue;
        glyph.s.forEach((pts, index) => {
          let moved = pts.map((v, i) => (i % 2 ? v + baseY : v + x));
          const deferred = 'ijt'.includes(char) && index > 0;
          if (deferred && char !== 't') {
            const mx = (moved[0] + moved[2]) / 2;
            const my = (moved[1] + moved[3]) / 2;
            moved = moved.map((v, i) => (i % 2 ? my + (v - my) * DOT_SCALE : mx + (v - mx) * DOT_SCALE));
          }
          (deferred ? later : main).push(moved);
        });
        x += glyph.w;
      }
      const chains: number[][] = [];
      for (const pts of main) {
        const prev = chains[chains.length - 1];
        if (prev && Math.hypot(prev[prev.length - 2] - pts[0], prev[prev.length - 1] - pts[1]) < JOIN_DISTANCE) {
          prev.push(...pts.slice(2));
        } else {
          chains.push(pts.slice());
        }
      }
      lineStrokes.push(...chains, ...later);
      x += GLYPHS[' '].w * 0.7;
    }
    let lo = Infinity;
    let hi = -Infinity;
    for (const s of lineStrokes) {
      for (let i = 0; i < s.length; i += 2) {
        lo = Math.min(lo, s[i]);
        hi = Math.max(hi, s[i]);
      }
    }
    const shift = -(lo + hi) / 2;
    for (const s of lineStrokes) for (let i = 0; i < s.length; i += 2) s[i] += shift;
    strokes.push(...lineStrokes);
  });
  return strokes;
}

/** Catmull-Rom 插值：把折线骨架变成平滑曲线，仍是同一笔 */
export function smooth(points: number[], segments = 4): number[] {
  const n = points.length / 2;
  if (n < 3) return points.slice();
  const at = (i: number): [number, number] => {
    const k = Math.min(n - 1, Math.max(0, i));
    return [points[2 * k], points[2 * k + 1]];
  };
  const out: number[] = [];
  for (let i = 0; i < n - 1; i++) {
    const [p0, p1, p2, p3] = [at(i - 1), at(i), at(i + 1), at(i + 2)];
    for (let j = 0; j < segments; j++) {
      const t = j / segments;
      const t2 = t * t;
      const t3 = t2 * t;
      for (let k = 0; k < 2; k++) {
        out.push(
          0.5 *
            (2 * p1[k] +
              (-p0[k] + p2[k]) * t +
              (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2 +
              (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3),
        );
      }
    }
  }
  out.push(...at(n - 1));
  return out;
}

export interface PenStroke {
  /** 屏幕坐标 x0, y0, x1, y1, ... */
  points: number[];
  /** 从这一笔起点到各点的累计长度 */
  lengths: number[];
  /** 这一笔在整段书写里开始的位置（按笔迹长度计，含提笔停顿） */
  start: number;
}

export interface Handwriting {
  strokes: PenStroke[];
  total: number;
  left: number;
  right: number;
  lineWidth: number;
}

/** 把文字排到宽 width、高 height 的画面中央 */
export function layoutHandwriting(lines: string[], width: number, height: number): Handwriting {
  const curves = orderStrokes(lines).map((s) => smooth(s));
  let x0 = Infinity;
  let x1 = -Infinity;
  let y0 = Infinity;
  let y1 = -Infinity;
  for (const s of curves) {
    for (let i = 0; i < s.length; i += 2) {
      x0 = Math.min(x0, s[i]);
      x1 = Math.max(x1, s[i]);
      y0 = Math.min(y0, s[i + 1]);
      y1 = Math.max(y1, s[i + 1]);
    }
  }
  const k = Math.min((width * 0.74) / (x1 - x0), (height * (lines.length > 1 ? 0.5 : 0.34)) / (y1 - y0));
  const cx = (x0 + x1) / 2;
  const cy = (y0 + y1) / 2;
  const toX = (v: number) => width / 2 + (v - cx) * k;
  const toY = (v: number) => height / 2 - (v - cy) * k;
  let cursor = 0;
  const strokes = curves.map((s, index) => {
    const points = s.map((v, i) => (i % 2 ? toY(v) : toX(v)));
    const lengths = [0];
    for (let i = 2; i < points.length; i += 2) {
      lengths.push(lengths[lengths.length - 1] + Math.hypot(points[i] - points[i - 2], points[i + 1] - points[i - 1]));
    }
    const start = cursor;
    cursor += lengths[lengths.length - 1];
    const next = curves[index + 1];
    if (next) {
      // 提笔移到下一笔：按距离留一点停顿
      const gap = Math.hypot(toX(next[0]) - points[points.length - 2], toY(next[1]) - points[points.length - 1]);
      cursor += 14 + Math.min(gap, 160) * 0.35;
    }
    return { points, lengths, start };
  });
  return {
    strokes,
    total: cursor,
    left: toX(x0),
    right: toX(x1),
    lineWidth: Math.max(1.8, Math.min(4.6, k * 20)),
  };
}
