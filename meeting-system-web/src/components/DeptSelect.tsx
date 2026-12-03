import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Checkbox } from '@/components/base/checkbox/checkbox';
import { ChevronDownSmall } from '@/components/foundations/icons/chevrons';
import { cx } from '@/utils/cx';
import { TagChips } from '@/components/TagChips';
import { departmentApi, type TreeNode } from '@/api/organization';
import { usePermission } from '@/hooks/usePermission';
import { NativeTree, type NativeTreeNode } from '@/components/native/NativeTree';

interface Props {
  value?: number[];
  onChange?: (values: number[]) => void;
  disabled?: boolean;
  placeholder?: string;
  /** 单选模式，对外仍保持 number[] 契约 */
  single?: boolean;
  /** 强制限定为本部门子树 */
  scopeDeptIds?: number[];
  [key: string]: any;
}

function subtree(nodes: TreeNode[], id: number | undefined): TreeNode[] {
  if (!id) return [];
  for (const n of nodes) {
    if (n.id === id) return [n];
    if (n.children?.length) {
      const found = subtree(n.children, id);
      if (found.length) return found;
    }
  }
  return [];
}

/** 部门树选择：Portal 面板 + 单选/多选（复选框），对外保持 number[] 契约。 */
export default function DeptSelect({ value, onChange, disabled, placeholder, single, scopeDeptIds }: Props) {
  const [rawTree, setRawTree] = useState<TreeNode[]>([]);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const [rect, setRect] = useState<{ top?: number; bottom?: number; left: number; width: number } | null>(null);
  const { user, deptLevel } = usePermission();

  useEffect(() => {
    departmentApi.tree(true).then(setRawTree).catch(() => setRawTree([]));
  }, []);

  // 按范围裁剪（scopeDeptIds 优先，否则按层级规则）
  const tree = useMemo<NativeTreeNode[]>(() => {
    let nodes = rawTree;
    if (scopeDeptIds?.length) {
      const allowed = new Set(scopeDeptIds);
      // 保留允许节点及其祖先，否则只有子树 id 时从根过滤会整棵树被裁空
      const prune = (list: TreeNode[]): TreeNode[] => list
        .map((n) => ({ ...n, children: n.children?.length ? prune(n.children) : undefined }))
        .filter((n) => allowed.has(n.id) || !!n.children?.length);
      nodes = prune(rawTree);
    } else if (deptLevel === 3) {
      nodes = subtree(rawTree, user?.department_id);
    } else if (deptLevel >= 4) {
      nodes = subtree(rawTree, user?.department_id).map((n) => ({ ...n, children: undefined }));
    }
    return nodes as NativeTreeNode[];
  }, [rawTree, scopeDeptIds, deptLevel, user?.department_id]);

  // 搜索部门名称时保留匹配节点及其父级层级
  const shownTree = useMemo<NativeTreeNode[]>(() => {
    const q = query.trim().toLowerCase();
    if (!q) return tree;
    const filter = (list: NativeTreeNode[]): NativeTreeNode[] => list.flatMap((n) => {
      const children = n.children?.length ? filter(n.children) : undefined;
      const matched = n.name.toLowerCase().includes(q);
      return matched || children?.length ? [{ ...n, children }] : [];
    });
    return filter(tree);
  }, [tree, query]);

  useEffect(() => {
    if (!open) { setRect(null); return; }
    const update = () => {
      const el = triggerRef.current;
      if (!el) return;
      const r = el.getBoundingClientRect();
      const spaceBelow = window.innerHeight - r.bottom;
      const below = spaceBelow > 220 || spaceBelow > r.top;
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

  const selected = (value ?? []).map(String);
  const allNodes = (list: NativeTreeNode[]): NativeTreeNode[] => list.flatMap((n) => [n, ...(n.children ? allNodes(n.children) : [])]);
  const labels = allNodes(tree).filter((n) => selected.includes(String(n.id))).map((n) => n.name);

  const toggle = (id: number | string, on: boolean) => {
    if (single) { onChange?.(on ? [Number(id)] : []); setOpen(false); return; }
    const next = on ? [...selected, String(id)] : selected.filter((x) => x !== String(id));
    onChange?.(next.map(Number));
  };

  // 多选时在树节点标题旁渲染复选框；单选时点击标题即选中
  const renderTitle = (node: NativeTreeNode) => (
    <span className="native-dept-tree-node">
      {!single && (
        <Checkbox size="sm" isSelected={selected.includes(String(node.id))} onChange={(v) => toggle(node.id, v)} aria-label={`选择 ${node.name}`} />
      )}
      <span onClick={() => single && toggle(node.id, true)} className={single ? 'is-clickable' : ''}>{node.name}</span>
    </span>
  );

  return (
    <div ref={rootRef} className="native-select-root">
      <button
        ref={triggerRef}
        type="button"
        className={cx('native-select-trigger', !labels.length && 'is-placeholder')}
        disabled={disabled}
        onClick={() => { if (!disabled) setOpen((v) => !v); }}
        aria-haspopup="tree"
        aria-expanded={open}
      >
        <span className="native-select-values">
          {labels.length ? (
            <TagChips
              items={allNodes(tree).filter((n) => selected.includes(String(n.id))).map((n, i) => ({
                key: String(n.id), label: n.name, color: (['cyan', 'lime', 'blue', 'purple'] as const)[i % 4],
              }))}
              onRemove={(id) => toggle(Number(id), false)}
              disabled={disabled || single}
              max={3}
            />
          ) : (placeholder ?? '选择参会部门')}
        </span>
        <ChevronDownSmall className="native-select-chevron" aria-hidden />
      </button>
      {open && rect && createPortal(
        <div
          ref={panelRef}
          className="native-select-panel native-select-tree-panel"
          style={{
            position: 'fixed', top: rect.top, bottom: rect.bottom,
            left: rect.left, minWidth: Math.max(rect.width, 260), zIndex: 2000,
          }}
        >
          <input
            className="native-select-search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜索部门名称"
            aria-label="搜索部门名称"
          />
          <NativeTree key={query || 'all'} nodes={shownTree} defaultExpandAll={!query} showLine renderTitle={renderTitle}
            selectedId={single ? selected[0] : undefined} />
        </div>,
        document.body,
      )}
    </div>
  );
}
