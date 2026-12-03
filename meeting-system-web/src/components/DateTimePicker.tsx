import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { CalendarOutlined, LeftOutlined, RightOutlined } from '@ant-design/icons';
import { Button } from '@/components/base/buttons/button';
import { cx } from '@/utils/cx';

interface Props {
  value?: string;
  onChange?: (value: string) => void;
  placeholder?: string;
  ariaLabel?: string;
  className?: string;
  disabled?: boolean;
  /** 仅选择年月日，不显示时分 */
  dateOnly?: boolean;
}

function parseValue(value?: string): Date | null {
  if (!value) return null;
  const [datePart, timePart = '00:00'] = String(value).split('T');
  const [y, m, d] = datePart.split('-').map(Number);
  if (!y || !m || !d) return null;
  const [hh, mm] = timePart.split(':').map(Number);
  return new Date(y, m - 1, d, hh || 0, mm || 0);
}

function pad(n: number) { return String(n).padStart(2, '0'); }

function formatValue(date: Date | null, dateOnly: boolean): string {
  if (!date) return '';
  const day = `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
  return dateOnly ? day : `${day}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function displayValue(value: string, dateOnly: boolean): string {
  if (!value) return '';
  return dateOnly ? value : value.replace('T', ' ');
}

/** BoardUI 风格日期时间选择器：月历选年月日 + 时分输入，浮层 Portal 到 body。 */
export default function DateTimePicker({
  value, onChange, placeholder, ariaLabel, className, disabled, dateOnly = false,
}: Props) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const [rect, setRect] = useState<{ top?: number; bottom?: number; left: number; width: number } | null>(null);
  const [pending, setPending] = useState<Date | null>(null);
  const [hour, setHour] = useState(0);
  const [minute, setMinute] = useState(0);

  useEffect(() => {
    if (!open) { setRect(null); return; }
    const update = () => {
      const el = triggerRef.current;
      if (!el) return;
      const r = el.getBoundingClientRect();
      const spaceBelow = window.innerHeight - r.bottom;
      const below = spaceBelow > 360 || spaceBelow > r.top;
      setRect({
        top: below ? r.bottom + 4 : undefined,
        bottom: below ? undefined : window.innerHeight - r.top + 4,
        left: r.left, width: r.width,
      });
    };
    update();
    window.addEventListener('scroll', update, true);
    window.addEventListener('resize', update);
    return () => { window.removeEventListener('scroll', update, true); window.removeEventListener('resize', update); };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      const t = e.target as Node;
      if (rootRef.current?.contains(t) || panelRef.current?.contains(t)) return;
      setOpen(false);
    };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [open]);

  const openPanel = () => {
    if (disabled) return;
    const parsed = parseValue(value);
    setPending(parsed ?? new Date());
    setHour(parsed?.getHours() ?? 0);
    setMinute(parsed?.getMinutes() ?? 0);
    setOpen(true);
  };

  const cursor = pending ?? new Date();
  const year = cursor.getFullYear();
  const month = cursor.getMonth();
  const firstWeekday = (new Date(year, month, 1).getDay() + 6) % 7; // 周一为一周起点
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const todayKey = formatValue(new Date(), true);
  const selectedKey = pending ? formatValue(pending, true) : '';
  const cells = useMemo(() => {
    const list: Array<{ key: string; day: number; muted: boolean } | null> = [];
    const start = new Date(year, month, 1 - firstWeekday);
    for (let i = 0; i < 42; i++) {
      const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
      list.push({ key: formatValue(d, true), day: d.getDate(), muted: d.getMonth() !== month });
    }
    return list;
  }, [year, month, firstWeekday]);

  const pickDay = (key: string) => {
    const [y, m, d] = key.split('-').map(Number);
    setPending(new Date(y, m - 1, d, hour, minute));
  };

  const updateTime = (h: number, m: number) => {
    setHour(h); setMinute(m);
    setPending((prev) => {
      const base = prev ?? new Date();
      const next = new Date(base);
      next.setHours(h, m, 0, 0);
      return next;
    });
  };

  const commit = (next: Date | null | string) => {
    onChange?.(typeof next === 'string' ? next : formatValue(next, dateOnly));
    setOpen(false);
  };

  return (
    <div ref={rootRef} className={cx('dtp-root', className)}>
      <button ref={triggerRef} type="button" className={cx('dtp-trigger', !value && 'is-placeholder')}
        disabled={disabled} onClick={openPanel} aria-label={ariaLabel ?? placeholder ?? '选择日期时间'}>
        <span>{displayValue(value ?? '', dateOnly) || (placeholder ?? (dateOnly ? '选择日期' : '选择日期时间'))}</span>
        <CalendarOutlined className="dtp-icon" />
      </button>
      {open && rect && createPortal(
        <div ref={panelRef} className="dtp-panel"
          style={{ position: 'fixed', top: rect.top, bottom: rect.bottom, left: rect.left, minWidth: Math.max(rect.width, 296), zIndex: 2100 }}>
          <div className="dtp-head">
            <button className="dtp-nav" aria-label="上个月" onClick={() => {
              const days = new Date(year, month, 0).getDate();
              setPending(new Date(year, month - 1, Math.min(cursor.getDate(), days), hour, minute));
            }}>
              <LeftOutlined />
            </button>
            <select className="dtp-select" value={year} aria-label="选择年份"
              onChange={(e) => setPending(new Date(Number(e.target.value), month, Math.min(cursor.getDate(), new Date(Number(e.target.value), month + 1, 0).getDate()), hour, minute))}>
              {Array.from({ length: 21 }, (_, i) => new Date().getFullYear() - 10 + i).map((y) => <option key={y} value={y}>{y} 年</option>)}
            </select>
            <select className="dtp-select dtp-select-month" value={month} aria-label="选择月份"
              onChange={(e) => {
                const m = Number(e.target.value);
                setPending(new Date(year, m, Math.min(cursor.getDate(), new Date(year, m + 1, 0).getDate()), hour, minute));
              }}>
              {Array.from({ length: 12 }, (_, i) => <option key={i} value={i}>{i + 1} 月</option>)}
            </select>
            <button className="dtp-nav" aria-label="下个月"
              onClick={() => setPending(new Date(year, month + 1, Math.min(cursor.getDate(), new Date(year, month + 2, 0).getDate()), hour, minute))}>
              <RightOutlined />
            </button>
          </div>
          <div className="dtp-weekdays">
            {['一', '二', '三', '四', '五', '六', '日'].map((w) => <span key={w}>{w}</span>)}
          </div>
          <div className="dtp-grid">
            {cells.map((cell, i) => cell ? (
              <button key={cell.key}
                className={cx('dtp-cell', cell.muted && 'is-muted', cell.key === todayKey && 'is-today', cell.key === selectedKey && 'is-selected')}
                onClick={() => pickDay(cell.key)}>{cell.day}</button>
            ) : <span key={`e${i}`} className="dtp-cell is-empty" />)}
          </div>
          {!dateOnly && (
            <div className="dtp-time">
              <span>时间</span>
              <input type="number" min={0} max={23} value={hour} aria-label="小时"
                onChange={(e) => updateTime(Math.max(0, Math.min(23, Number(e.target.value) || 0)), minute)} />
              <b>:</b>
              <input type="number" min={0} max={59} value={minute} aria-label="分钟"
                onChange={(e) => updateTime(hour, Math.max(0, Math.min(59, Number(e.target.value) || 0)))} />
              <button className="dtp-now" onClick={() => { const n = new Date(); updateTime(n.getHours(), n.getMinutes()); }}>现在</button>
            </div>
          )}
          <div className="dtp-foot">
            <Button size="xs" variant="ghost" onClick={() => commit('')}>清空</Button>
            <Button size="xs" variant="secondary" onClick={() => setOpen(false)}>取消</Button>
            <Button size="xs" variant="primary" onClick={() => commit(formatValue(pending, dateOnly))}>确定</Button>
          </div>
        </div>,
        document.body,
      )}
    </div>
  );
}
