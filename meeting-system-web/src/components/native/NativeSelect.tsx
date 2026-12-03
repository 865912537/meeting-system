import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Checkbox } from '@/components/base/checkbox/checkbox';
import { ChevronDownSmall } from '@/components/foundations/icons/chevrons';
import { cx } from '@/utils/cx';
import { NativeTree, type NativeTreeNode } from './NativeTree';
import { TagChips } from '@/components/TagChips';

interface PortalRect {
  top?: number;
  bottom?: number;
  left: number;
  width: number;
}

/**
 * 下拉面板 Portal 到 body（fixed 定位）：
 * 1) 避免被 Modal 的 overflow-clip 裁剪；
 * 2) 避免 Modal 的 transform 创建定位上下文，使 fixed 相对弹窗而非视口定位导致面板错位。
 */
function useDropdownPortal(open: boolean, triggerRef: React.RefObject<HTMLElement>) {
  const [rect, setRect] = useState<PortalRect | null>(null);
  useLayoutEffect(() => {
    if (!open || !triggerRef.current) { setRect(null); return; }
    const update = () => {
      const el = triggerRef.current;
      if (!el) return;
      const r = el.getBoundingClientRect();
      const spaceBelow = window.innerHeight - r.bottom;
      const placeBelow = spaceBelow > 220 || spaceBelow > r.top;
      setRect({
        top: placeBelow ? r.bottom + 4 : undefined,
        bottom: placeBelow ? undefined : window.innerHeight - r.top + 4,
        left: r.left,
        width: r.width,
      });
    };
    update();
    window.addEventListener('scroll', update, true);
    window.addEventListener('resize', update);
    return () => {
      window.removeEventListener('scroll', update, true);
      window.removeEventListener('resize', update);
    };
  }, [open, triggerRef]);
  return rect;
}

/** 把下拉面板渲染到 document.body，返回 null 时什么都不渲染。 */
function DropdownPanel({ rect, panelRef, className, minWidth, children }: {
  rect: PortalRect | null;
  panelRef: React.RefObject<HTMLDivElement>;
  className: string;
  minWidth: number;
  children: React.ReactNode;
}) {
  if (!rect) return null;
  return createPortal(
    <div
      ref={panelRef}
      className={className}
      style={{
        position: 'fixed', top: rect.top, bottom: rect.bottom,
        left: rect.left, minWidth: Math.max(rect.width, minWidth), zIndex: 2000,
      }}
    >
      {children}
    </div>,
    document.body,
  );
}

function useOutsideClose(open: boolean, setOpen: (v: boolean) => void, rootRef: React.RefObject<HTMLElement>, panelRef: React.RefObject<HTMLElement>) {
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      const t = e.target as Node;
      if (rootRef.current?.contains(t) || panelRef.current?.contains(t)) return;
      setOpen(false);
    };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [open, setOpen, rootRef, panelRef]);
}

export interface SelectOption {
  value: number | string;
  label: string;
}

/* ---------------------------------------------- 树形单选（部门选择） ------- */

interface NativeTreeSelectProps {
  nodes: NativeTreeNode[];
  value?: number | string | null;
  onChange?: (value: number | string | null) => void;
  placeholder?: string;
  disabled?: boolean;
  className?: string;
}

export function NativeTreeSelect({
  nodes,
  value,
  onChange,
  placeholder = '请选择',
  disabled,
  className,
}: NativeTreeSelectProps) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const rect = useDropdownPortal(open, triggerRef);
  useOutsideClose(open, setOpen, rootRef, panelRef);

  const findLabel = (list: NativeTreeNode[]): string => {
    if (value == null) return '';
    for (const n of list) {
      if (String(n.id) === String(value)) return n.name;
      if (n.children?.length) {
        const hit = findLabel(n.children);
        if (hit) return hit;
      }
    }
    return '';
  };
  const label = findLabel(nodes);

  return (
    <div ref={rootRef} className={cx('native-select-root', className)}>
      <button
        ref={triggerRef}
        type="button"
        className={cx('native-select-trigger', !label && 'is-placeholder')}
        disabled={disabled}
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="tree"
        aria-expanded={open}
      >
        <span className="native-select-value">{label || placeholder}</span>
        <ChevronDownSmall className="native-select-chevron" aria-hidden />
      </button>
      <DropdownPanel
        rect={open ? rect : null}
        panelRef={panelRef}
        className="native-select-panel native-select-tree-panel"
        minWidth={0}
      >
        <NativeTree
          nodes={nodes}
          defaultExpandAll
          showLine
          selectedId={value}
          onSelect={(node) => { onChange?.(node.id); setOpen(false); }}
        />
      </DropdownPanel>
    </div>
  );
}

/* ---------------------------------------------- 多选（角色选择） ---------- */

interface NativeMultiSelectProps {
  options: SelectOption[];
  value?: Array<number | string>;
  onChange?: (value: Array<number | string>) => void;
  placeholder?: string;
  disabled?: boolean;
  className?: string;
}

export function NativeMultiSelect({
  options,
  value = [],
  onChange,
  placeholder = '请选择',
  disabled,
  className,
}: NativeMultiSelectProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const rect = useDropdownPortal(open, triggerRef);
  useOutsideClose(open, setOpen, rootRef, panelRef);

  const selected = value.map(String);
  const labels = options.filter((o) => selected.includes(String(o.value))).map((o) => o.label);
  const visible = query
    ? options.filter((o) => o.label.toLowerCase().includes(query.toLowerCase()))
    : options;
  const toggle = (key: number | string, on: boolean) => {
    const k = String(key);
    const next = on ? [...selected, k] : selected.filter((x) => x !== k);
    onChange?.(next);
  };

  return (
    <div ref={rootRef} className={cx('native-select-root', className)}>
      <button
        ref={triggerRef}
        type="button"
        className={cx('native-select-trigger native-multi-trigger', !labels.length && 'is-placeholder')}
        disabled={disabled}
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="listbox"
        aria-expanded={open}
      >
        <span className="native-select-values">
          {labels.length ? (
            <TagChips
              items={options.filter((o) => selected.includes(String(o.value))).map((o, i) => ({
                key: String(o.value), label: o.label, color: (['purple', 'blue', 'cyan', 'lime'] as const)[i % 4],
              }))}
              onRemove={(key) => toggle(key, false)}
              disabled={disabled}
              max={3}
            />
          ) : placeholder}
        </span>
        <ChevronDownSmall className="native-select-chevron" aria-hidden />
      </button>
      <DropdownPanel
        rect={open ? rect : null}
        panelRef={panelRef}
        className="native-select-panel native-multi-panel"
        minWidth={220}
      >
        <input
          className="native-select-search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="搜索"
          aria-label="搜索选项"
        />
        <div className="native-select-options">
          {visible.map((o) => (
            <label className="native-select-option" key={String(o.value)}>
              <Checkbox
                size="sm"
                isSelected={selected.includes(String(o.value))}
                onChange={(v) => toggle(o.value, v)}
              />
              <span>{o.label}</span>
            </label>
          ))}
          {!visible.length && <div className="native-select-empty">无匹配项</div>}
        </div>
      </DropdownPanel>
    </div>
  );
}
