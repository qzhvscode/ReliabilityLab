/** 趋势类别的显示名称，键与后端 TrendKind 的取值一致 */
export const TREND_LABELS: Record<string, { label: string; badgeClass: string }> = {
  GROWTH: { label: '可靠性增长', badgeClass: 'badge-olive' },
  S_SHAPED: { label: 'S 型增长', badgeClass: 'badge-indigo' },
  STABLE: { label: '平稳', badgeClass: 'badge-amber' },
  DECAY: { label: '可靠性退化', badgeClass: 'badge-rubric' },
  INSUFFICIENT: { label: '证据不足', badgeClass: 'badge' },
};

export const trendLabel = (trend: string): string => TREND_LABELS[trend]?.label ?? trend;
