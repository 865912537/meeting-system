import type { ChipColor } from '@/components/base/badges/chip';
import { cx } from '@/utils/cx';

export interface TagChipItem {
  key: string;
  label: string;
  color?: ChipColor;
}

/**
 * 输入框内的彩色标签组（ComboBox 多选风格）：每个标签带颜色与 × 删除按钮。
 * 供 UserSelect / DeptSelect / UserTreeSelect / NativeMultiSelect 共用，
 * 触发器仍由各组件自己渲染，这里只负责已选项的标签展示。
 */
export function TagChips({
  items,
  onRemove,
  disabled,
  max = 3,
  className,
}: {
  items: TagChipItem[];
  onRemove?: (key: string) => void;
  disabled?: boolean;
  max?: number;
  className?: string;
}) {
  if (!items.length) return null;
  const shown = items.slice(0, max);
  const rest = items.length - shown.length;
  const colorClass: Record<ChipColor, string> = {
    orange: 'tag-orange', lime: 'tag-lime', rose: 'tag-rose', yellow: 'tag-yellow',
    cyan: 'tag-cyan', blue: 'tag-blue', purple: 'tag-purple', neutral: 'tag-neutral',
    gray: 'tag-neutral', soft: 'tag-neutral',
  };
  return (
    <span className={cx('tag-chips', className)}>
      {shown.map((item) => (
        <span className={cx('tag-chip', colorClass[item.color ?? 'blue'])} key={item.key}>
          <span className="tag-chip-label">{item.label}</span>
          {!disabled && onRemove && (
            <button
              type="button"
              className="tag-chip-remove"
              aria-label={`移除 ${item.label}`}
              onClick={(e) => { e.stopPropagation(); onRemove(item.key); }}
            >×</button>
          )}
        </span>
      ))}
      {rest > 0 && <span className="tag-chip tag-chip-more">+{rest}</span>}
    </span>
  );
}
