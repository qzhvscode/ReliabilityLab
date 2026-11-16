/**
 * 科学数值格式化工具
 * 遵循项目规范：保留 4 位有效数字 (toPrecision(4))，避免小量 (如 b ≈ 3.5e-5, MSPE 等) 被四舍五入为 0.00
 * 空值和非法值明确显示为“无”
 */
export function formatScientific(
  val: number | null | undefined,
  precision = 4
): string {
  if (val == null || !Number.isFinite(val)) {
    return '无';
  }
  const abs = Math.abs(val);
  if (abs === 0) {
    return '0';
  }
  // 极小量 (< 1e-3) 或极大量 (>= 1e5) 采用科学计数法
  if (abs < 0.001 || abs >= 100000) {
    return val.toExponential(precision - 1);
  }
  // 在常规范围内使用有效数字显示
  return Number(val.toPrecision(precision)).toString();
}
