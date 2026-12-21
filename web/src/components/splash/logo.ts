/** ReliabilityLab 定稿 Logo，坐标原样使用，不要重画。 */

export interface TracePath {
  id: string;
  /** 在勾勒阶段里的开始时刻和持续时长，都是占整段的比例 */
  delay: number;
  duration: number;
  width: number;
  d: string;
}

export interface SolidPath {
  id: string;
  type: 'stroke' | 'fill';
  color: string;
  width?: number;
  fillRule?: CanvasFillRule;
  d: string;
}

export const RLAB_LOGO: { viewBox: string; tracePaths: TracePath[]; solidDarkPaths: SolidPath[] } = {
  viewBox: '0 0 240 240',
  tracePaths: [
    { id: 'brace-left', delay: 0.0, duration: 0.5, width: 3.5, d: 'M 48 44 C 38 44 36 50 36 60 L 36 108 C 36 116 32 119 26 120 C 32 121 36 124 36 132 L 36 180 C 36 190 38 196 48 196' },
    { id: 'r-body', delay: 0.12, duration: 0.65, width: 4.5, d: 'M 72 196 L 72 54 L 116 54 A 33 33 0 0 1 116 120 L 72 120' },
    { id: 'jm-stair', delay: 0.4, duration: 0.5, width: 4.0, d: 'M 82 125 L 103 125 L 103 147 L 123 147 L 123 169 L 143 169 L 143 191 L 168 191' },
    { id: 'diamond', delay: 0.78, duration: 0.22, width: 3.0, d: 'M 181 178.5 L 189.5 187 L 181 195.5 L 172.5 187 Z' },
    { id: 'brace-right', delay: 0.12, duration: 0.5, width: 3.5, d: 'M 192 44 C 202 44 204 50 204 60 L 204 108 C 204 116 208 119 214 120 C 208 121 204 124 204 132 L 204 180 C 204 190 202 196 192 196' },
  ],
  solidDarkPaths: [
    { id: 'brace-left', type: 'stroke', color: '#F5EFE6', width: 4, d: 'M 48 44 C 38 44 36 50 36 60 L 36 108 C 36 116 32 119 26 120 C 32 121 36 124 36 132 L 36 180 C 36 190 38 196 48 196' },
    { id: 'r-body', type: 'fill', color: '#C84B31', fillRule: 'evenodd', d: 'M 62 44 L 116 44 A 43 43 0 0 1 116 130 L 82 130 L 82 196 L 62 196 Z M 82 64 L 116 64 A 23 23 0 0 1 116 110 L 82 110 Z' },
    { id: 'jm-stair-red', type: 'fill', color: '#9E2A2B', d: 'M 108 120 L 116 120 L 116 134 L 136 134 L 136 156 L 156 156 L 156 178 L 168 178 L 168 186 L 148 186 L 148 164 L 128 164 L 128 142 L 108 142 Z' },
    { id: 'jm-stair-ink', type: 'fill', color: '#F5EFE6', d: 'M 82 120 L 108 120 L 108 142 L 128 142 L 128 164 L 148 164 L 148 186 L 168 186 L 168 196 L 138 196 L 138 174 L 118 174 L 118 152 L 98 152 L 98 130 L 82 130 Z' },
    { id: 'diamond', type: 'fill', color: '#FFE599', d: 'M 181 178.5 L 189.5 187 L 181 195.5 L 172.5 187 Z' },
    { id: 'brace-right', type: 'stroke', color: '#F5EFE6', width: 4, d: 'M 192 44 C 202 44 204 50 204 60 L 204 108 C 204 116 208 119 214 120 C 208 121 204 124 204 132 L 204 180 C 204 190 202 196 192 196' },
  ],
};

/** 浅色背景用的静态版：深色线条换成墨色，金色菱形换成朱砂色 */
const LIGHT_COLORS: Record<string, string> = { '#F5EFE6': '#2B2623', '#FFE599': '#C84B31' };

export const RLAB_LOGO_LIGHT: SolidPath[] = RLAB_LOGO.solidDarkPaths.map((p) => ({
  ...p,
  color: LIGHT_COLORS[p.color] ?? p.color,
}));
