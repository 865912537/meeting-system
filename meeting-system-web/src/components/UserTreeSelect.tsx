import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Checkbox } from '@/components/base/checkbox/checkbox';
import { ChevronDownSmall } from '@/components/foundations/icons/chevrons';
import { cx } from '@/utils/cx';
import { TagChips } from '@/components/TagChips';
import { departmentApi, userApi, type TreeNode, type UserItem } from '@/api/organization';
import { NativeTree, type NativeTreeNode } from '@/components/native/NativeTree';

interface Props {
  value?: number[];
  onChange?: (values: number[]) => void;
  /** 限定可选部门子树 */
  scopeDeptIds?: number[];
  disabled?: boolean;
  placeholder?: string;
  [key: string]: any;
}

/**
 * 部门树状人员选择器：部门节点勾选（自动选中该部门及下级全部人员），人员为叶子。
 * 对外保持 number[]（用户 ID）契约。
 */
export default function UserTreeSelect({ value, onChange, scopeDeptIds, disabled, placeholder }: Props) {
  const [tree, setTree] = useState<NativeTreeNode[]>([]);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const [rect, setRect] = useState<{
    top?: number; bottom?: number; left: number; width: number; mode: 'dialog' | 'body';
  } | null>(null);
  // 部门 id → 该部门及下级全部用户 id 列表
  const deptUsersRef = useRef<Map<string, number[]>>(new Map());

  useEffect(() => {
    let cancelled = false;
    Promise.all([departmentApi.tree(true), userApi.search('', 100)]).then(([rows, users]) => {
      if (cancelled) return;
      const allowed = scopeDeptIds?.length ? new Set(scopeDeptIds) : null;
      const byDept = new Map<number, UserItem[]>();
      const looseUsers: UserItem[] = [];
      (users ?? []).forEach((u) => {
        if (!u.department_id) { looseUsers.push(u); return; }
        const arr = byDept.get(u.department_id) ?? [];
        arr.push(u);
        byDept.set(u.department_id, arr);
      });
      const deptUsers = new Map<string, number[]>();
      const collectUsers = (nodes: TreeNode[]): number[] => nodes.flatMap((n) => [
        ...(byDept.get(n.id) ?? []).map((u) => u.id),
        ...(n.children ? collectUsers(n.children) : []),
      ]);
      // 作用域是子树 id 时保留祖先节点，否则从根节点裁剪会把整棵树清空
      const prune = (nodes: TreeNode[]): TreeNode[] => nodes
        .map((n) => ({ ...n, children: n.children?.length ? prune(n.children) : undefined }))
        .filter((n) => !allowed || allowed.has(n.id) || (n.children?.length ?? 0) > 0);
      const build = (nodes: TreeNode[]): NativeTreeNode[] => prune(nodes).map((n) => {
        const people: NativeTreeNode[] = (byDept.get(n.id) ?? []).map((u) => ({
          id: `u-${u.id}`, name: `${u.real_name}（${u.username}）`, kind: 'user', userId: u.id,
        }));
        const childDepts = n.children?.length ? build(n.children) : [];
        const children = [...childDepts, ...people];
        deptUsers.set(`dept-${n.id}`, collectUsers([n]));
        return {
          id: `dept-${n.id}`, name: n.name, kind: 'dept', deptId: n.id,
          children: children.length ? children : undefined,
          disabled: children.length === 0,
        };
      });
      const built = build(rows);
      // 超管不限部门时，把无部门用户挂到虚拟节点，避免漏选
      if (!allowed && looseUsers.length) {
        deptUsers.set('dept-none', looseUsers.map((u) => u.id));
        built.unshift({
          id: 'dept-none', name: '未分配部门', kind: 'dept',
          children: looseUsers.map((u) => ({
            id: `u-${u.id}`, name: `${u.real_name}（${u.username}）`, kind: 'user', userId: u.id,
          })),
        });
      }
      deptUsersRef.current = deptUsers;
      setTree(built);
    }).catch(() => { setTree([]); });
    return () => { cancelled = true; };
  }, [scopeDeptIds]);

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
      // 弹窗内强制向下展开：向上会盖住标题，且弹窗已设置 overflow:visible
      const below = d ? true : (spaceBelow > 260 || spaceBelow > spaceAbove);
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

  const selected = new Set((value ?? []).map(String));
  const selectedTags = useMemo(() => {
    const tags: Array<{ key: string; label: string; color: 'lime' | 'blue' | 'cyan' | 'purple' | 'orange' }> = [];
    const colors = ['lime', 'blue', 'cyan', 'purple', 'orange'] as const;
    const walk = (nodes: NativeTreeNode[]) => nodes.forEach((n) => {
      if (n.kind === 'user' && selected.has(String(n.userId))) {
        tags.push({ key: String(n.userId), label: String(n.name), color: colors[tags.length % colors.length] });
      }
      if (n.children) walk(n.children);
    });
    walk(tree);
    // 树内找不到的已选 id（范围过滤后隐藏）也显示为标签
    (value ?? []).forEach((id) => {
      if (!tags.some((t) => t.key === String(id))) {
        tags.push({ key: String(id), label: `#${id}`, color: colors[tags.length % colors.length] });
      }
    });
    return tags;
  }, [tree, value]);

  const setUsers = (ids: number[], on: boolean) => {
    const next = new Set(selected);
    ids.forEach((id) => { if (on) next.add(String(id)); else next.delete(String(id)); });
    onChange?.(Array.from(next).map(Number));
  };
  const toggleNode = (node: NativeTreeNode, on: boolean) => {
    if (node.kind === 'user') { setUsers([Number(node.userId)], on); return; }
    const ids = deptUsersRef.current.get(String(node.id)) ?? [];
    setUsers(ids, on);
  };

  // 搜索时按名称过滤树（保留层级）
  const filterTree = (nodes: NativeTreeNode[], q: string): NativeTreeNode[] => {
    const result: NativeTreeNode[] = [];
    for (const n of nodes) {
      const children = n.children ? filterTree(n.children, q) : undefined;
      const match = String(n.name).toLowerCase().includes(q.toLowerCase());
      if (match || children?.length) result.push({ ...n, children });
    }
    return result;
  };
  const shownTree = query ? filterTree(tree, query) : tree;
  const nodeCount = useMemo(() => {
    const count = (nodes: NativeTreeNode[]): number =>
      nodes.reduce((total, n) => total + 1 + count(n.children ?? []), 0);
    return count(tree);
  }, [tree]);

  const renderTitle = (node: NativeTreeNode) => (
    <span className="native-dept-tree-node">
      {node.kind !== 'dept' || !node.disabled ? (
        <Checkbox
          size="sm"
          isSelected={node.kind === 'user' ? selected.has(String(node.userId)) : (deptUsersRef.current.get(String(node.id)) ?? []).length > 0 && (deptUsersRef.current.get(String(node.id)) ?? []).every((id) => selected.has(String(id)))}
          onChange={(v) => toggleNode(node, v)}
          aria-label={`选择 ${node.name}`}
        />
      ) : <span className="native-tree-check-spacer" />}
      <span>{node.name}</span>
    </span>
  );

  return (
    <div ref={rootRef} className="native-select-root">
      <button
        ref={triggerRef}
        type="button"
        className={cx('native-select-trigger', !selectedTags.length && 'is-placeholder')}
        disabled={disabled}
        onClick={() => { if (!disabled) setOpen((v) => !v); }}
        aria-haspopup="tree"
        aria-expanded={open}
      >
        <span className="native-select-values">
          {selectedTags.length ? (
            <TagChips items={selectedTags} onRemove={(key) => setUsers([Number(key)], false)} disabled={disabled} max={5} />
          ) : (placeholder ?? '按部门选择参会人员')}
        </span>
        <ChevronDownSmall className="native-select-chevron" aria-hidden />
      </button>
      {open && rect && createPortal(
        <div
          ref={panelRef}
          className="native-select-panel native-select-tree-panel"
          style={{
            position: rect.mode === 'dialog' ? 'absolute' : 'fixed',
            top: rect.top, bottom: rect.bottom,
            left: rect.left, minWidth: Math.max(rect.width, 300), zIndex: 2000,
          }}
        >
          <input
            className="native-select-search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜索部门或人员"
            aria-label="搜索部门或人员"
          />
          <NativeTree key={`${query || 'all'}-${nodeCount}`} nodes={shownTree}
            defaultExpandAll={!!query || nodeCount <= 40} showLine renderTitle={renderTitle} />
        </div>,
        rect.mode === 'dialog'
          ? (triggerRef.current?.closest('[role="dialog"]') as HTMLElement | null) ?? document.body
          : document.body,
      )}
    </div>
  );
}
