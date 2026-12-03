import type { ReactNode } from 'react';
import { cx } from '@/utils/cx';

interface NativeFormFieldProps {
  label?: ReactNode;
  required?: boolean;
  hint?: ReactNode;
  error?: string | null;
  children: ReactNode;
  className?: string;
}

/** 统一表单字段：标签 + 必填星号 + 控件 + 提示/错误。 */
export function NativeFormField({
  label,
  required,
  hint,
  error,
  children,
  className,
}: NativeFormFieldProps) {
  return (
    <div className={cx('native-field', className)}>
      {label != null && (
        <label className="native-field-label">
          {label}
          {required && <span className="native-field-required">*</span>}
        </label>
      )}
      {children}
      {error ? (
        <div className="native-field-error">{error}</div>
      ) : hint != null ? (
        <div className="native-field-hint">{hint}</div>
      ) : null}
    </div>
  );
}
