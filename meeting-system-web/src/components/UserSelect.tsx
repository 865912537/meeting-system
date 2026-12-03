import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Checkbox } from '@/components/base/checkbox/checkbox';
import { ChevronDownSmall } from '@/components/foundations/icons/chevrons';
import { cx } from '@/utils/cx';
import { departmentApi, userApi, type UserItem } from '@/api/organization';
import { usePermission } from '@/hooks/usePermission';
import { subtreeDepartmentIds } from '@/utils/department';
import { TagChips } from '@/components/TagChips';

interface Props {
  value?: number[];
  onChange?: (values: number[]) => void;
  onlySameDepartment?: boolean;
  /** 仅显示具备参会负责人角色（含管理员）的用户 */
  onlyMeetingLeader?: boolean;
  /** 限定可选用户所在部门 */
  departmentIds?: number[];
  /** 强制限定为指定部门子树 */
  scopeDeptIds?: number[];
  /** 单选模式，对外仍保持 number[] 契约 */
  single?: boolean;
  disabled?: boolean;
  placeholder?: string;
  [key: string]: any;
}

/** 人员搜索选择：Portal 面板 + 关键词搜索 + 部门范围过滤，对外保持 number[] 契约。 */
export default function UserSelect({
  value, onChange, onlySameDepartment, onlyMeetingLeader, departmentIds, scopeDeptIds, single, disabled, placeholder,
}: Props) {
  const [options, setOptions] = useState<UserItem[]>([]);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const [rect, setRect] = useState<{
    top?: number; bottom?: number; left: number; width: number; mode: 'dialog' | 'body';
  } | null>(null);
  const { user, deptLevel } = usePermission();
  const [defaultScopeIds, setDefaultScopeIds] = useState<number[] | null>(null);

  useEffect(() => {
    if (departmentIds || scopeDeptIds) return;
    if (deptLevel <= 2) { setDefaultScopeIds(null); return; }
    if (user?.department_id && deptLevel >= 4) { setDefaultScopeIds([user.department_id]); return; }
    departmentApi.tree(true)
      .then((rows) => setDefaultScopeIds(subtreeDepartmentIds(rows, user?.department_id)))
      .catch(() => setDefaultScopeIds([]));
  }, [departmentIds, scopeDeptIds, deptLevel, user?.department_id]);

  const load = async (keyword = '') => {
    setLoading(true);
    try {
      const rows = await userApi.search(keyword);
      const allowed = departmentIds ?? scopeDeptIds ?? defaultScopeIds;
      setOptions(rows.filter((row) => {
        if (onlySameDepartment && row.department_id !== user?.department_id) return false;
        if (onlyMeetingLeader && !row.is_meeting_leader) return false;
        if (!allowed) return true;
        return allowed.includes(row.department_id);
      }));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { void load(); }, [departmentIds, scopeDeptIds, defaultScopeIds, onlySameDepartment, onlyMeetingLeader, user?.department_id]);

  // Portal 定位：普通页面挂 body（fixed）；弹窗内挂 dialog 本身（absolute），
  // 这样既避开 Modal transform 对 fixed 的影响，又不会脱离 React Aria 的焦点陷阱/遮罩判定。
  useEffect(() => {
    if (!open) { setRect(null); return; }
    const update = () => {
      const el = triggerRef.current;
      if (!el) return;
      const dialog = el.closest('[role="dialog"]') as HTMLElement | null;
      const r = el.getBoundingClientRect();
      const d = dialog?.getBoundingClientRect();
      const mode: 'dialog' | 'body' = d ? 'dialog' : 'body';
      const spaceBelow = d ? d.bottom - r.bottom : window.innerHeight - r.bottom;
      const spaceAbove = d ? r.top - d.top : r.top;
      const below = spaceBelow > 220 || spaceBelow > spaceAbove;
      setRect({
        top: below ? (d ? r.bottom - d.top + 4 : r.bottom + 4) : undefined,
        bottom: below ? undefined : (d ? d.bottom - r.top + 4 : window.innerHeight - r.top + 4),
        left: d ? r.left - d.left : r.left,
        width: r.width,
        mode,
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

  const selected = (value ?? []).map(String);
  const labels = options.filter((o) => selected.includes(String(o.id)))
    .map((o) => `${o.real_name}（${o.department_name ?? o.department?.name ?? '-'}）`);
  const toggle = (id: number, on: boolean) => {
    if (single) { onChange?.(on ? [id] : []); setOpen(false); return; }
    const next = on ? [...selected, String(id)] : selected.filter((x) => x !== String(id));
    onChange?.(next.map(Number));
  };

  return (
    <div ref={rootRef} className="native-select-root">
      <button
        ref={triggerRef}
        type="button"
        className={cx('native-select-trigger', !labels.length && 'is-placeholder')}
        disabled={disabled}
        onClick={() => { if (!disabled) { setOpen((v) => !v); if (!open) void load(query); } }}
        aria-haspopup="listbox"
        aria-expanded={open}
      >
        <span className="native-select-values">
          {labels.length ? (
            <TagChips
              items={options.filter((o) => selected.includes(String(o.id))).map((o, i) => ({
                key: String(o.id),
                label: `${o.real_name}（${o.department_name ?? o.department?.name ?? '-'}）`,
                color: (['blue', 'lime', 'cyan', 'purple', 'orange'] as const)[i % 5],
              }))}
              onRemove={(id) => toggle(Number(id), false)}
              disabled={disabled || single}
              max={3}
            />
          ) : (placeholder ?? '输入姓名搜索或下拉选择')}
        </span>
        <ChevronDownSmall className="native-select-chevron" aria-hidden />
      </button>
      {open && rect && createPortal(
        <div
          ref={panelRef}
          className="native-select-panel native-multi-panel"
          style={{
            position: rect.mode === 'dialog' ? 'absolute' : 'fixed',
            top: rect.top, bottom: rect.bottom,
            left: rect.left, minWidth: Math.max(rect.width, 260), zIndex: 2000,
          }}
        >
          <input
            className="native-select-search"
            value={query}
            onChange={(e) => { setQuery(e.target.value); void load(e.target.value); }}
            placeholder="输入姓名搜索"
            aria-label="搜索人员"
            autoFocus
          />
          <div className="native-select-options">
            {options.map((o) => (
              <div className="native-select-option" key={o.id}>
                <Checkbox
                  size="sm"
                  isSelected={selected.includes(String(o.id))}
                  onChange={(v) => toggle(o.id, v)}
                >
                  {o.real_name}（{o.department_name ?? o.department?.name ?? '-'}）
                </Checkbox>
              </div>
            ))}
            {loading && <div className="native-select-empty">加载中…</div>}
            {!loading && !options.length && <div className="native-select-empty">无匹配人员</div>}
          </div>
        </div>,
        rect.mode === 'dialog'
          ? (triggerRef.current?.closest('[role="dialog"]') as HTMLElement | null) ?? document.body
          : document.body,
      )}
    </div>
  );
}