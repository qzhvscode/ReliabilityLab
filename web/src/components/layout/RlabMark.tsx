/** 浅色背景上的静态 Logo，图形和过渡动画里的完全一致 */

import React from 'react';
import { RLAB_LOGO, RLAB_LOGO_LIGHT } from '../splash/logo';

export const RlabMark: React.FC<{ className?: string }> = ({ className }) => (
  <svg className={className} viewBox={RLAB_LOGO.viewBox} aria-hidden="true" focusable="false">
    {RLAB_LOGO_LIGHT.map((p) =>
      p.type === 'fill' ? (
        <path key={p.id} d={p.d} fill={p.color} fillRule={p.fillRule} />
      ) : (
        <path key={p.id} d={p.d} fill="none" stroke={p.color} strokeWidth={p.width} strokeLinecap="round" strokeLinejoin="round" />
      ),
    )}
  </svg>
);
