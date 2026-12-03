import { useState, type ReactNode } from 'react';
import { Checkbox } from '@/components/base/checkbox/checkbox';
import { cx } from '@/utils/cx';

export interface NativeTreeNode {
  id: number | string;
  name: string;
  children?: NativeTreeNode[];
  [key: string]: unknown;
}

interface NativeTreeProps {
  nodes: NativeTreeNode[];
  /** 默认全部展开。false 时全部折叠。 */
  defaultExpandAll?: boolean;
  /** 显示连接线（缩进竖线）。 */
  showLine?: boolean;
  /** 自定义节点标题（含操作按钮）。 */
  renderTitle?: (node: NativeTreeNode) => ReactNode;
  /** 显示复选框（权限树）。 */
  checkable?: boolean;
  checkedKeys?: Array<number | string>;
  onCheck?: (keys: Array<number | string>) => void;
  /** 单选高亮（树形下拉选择）。 */
  selectedId?: number | string | null;
  onSelect?: (node: NativeTreeNode) => void;
  className?: string;
}

/**
 * 轻量递归树：React Aria 的 TreeView 对 children 中的 React 元素标题会触发
 * createTextNode 错误，且权限树需要 checkStrictly（父子独立勾选），故自绘。
 */
export function NativeTree({
  nodes,
  defaultExpandAll = true,
  showLine = true,
  renderTitle,
  checkable = false,
  checkedKeys = [],
  onCheck,
  selectedId,
  onSelect,
  className,
}: NativeTreeProps) {
  const allKeys = (list: NativeTreeNode[]): string[] =>
    list.flatMap((n) => [String(n.id), ...(n.children?.length ? allKeys(n.children) : [])]);

  const [collapsed, setCollapsed] = useState<Set<string>>(() =>
    defaultExpandAll ? new Set() : new Set(allKeys(nodes)),
  );

  const toggle = (id: number | string) => {
    setCollapsed((prev) => {
      const next = new Set(prev);
      const k = String(id);
      if (next.has(k)) next.delete(k);
      else next.add(k);
      return next;
    });
  };

  const checked = new Set(checkedKeys.map(String));
  const toggleCheck = (id: number | string, on: boolean) => {
    const next = new Set(checked);
    if (on) next.add(String(id));
    else next.delete(String(id));
    onCheck?.(Array.from(next));
  };

  const renderNode = (node: NativeTreeNode, level: number): ReactNode => {
    const children = node.children ?? [];
    const hasChildren = children.length > 0;
    const isCollapsed = collapsed.has(String(node.id));
    return (
      <div key={String(node.id)} className="native-tree-item">
        <div
          className={cx('native-tree-row', selectedId != null && String(selectedId) === String(node.id) && 'is-selected')}
          style={{ paddingLeft: level * 22 + 2 }}
        >
          <button
            type="button"
            className={cx('native-tree-toggle', !hasChildren && 'is-leaf')}
            onClick={() => hasChildren && toggle(node.id)}
            aria-label={isCollapsed ? '展开' : '收起'}
            tabIndex={hasChildren ? 0 : -1}
          >
            {hasChildren ? (isCollapsed ? '▶' : '▼') : '•'}
          </button>
          {checkable && (
            <Checkbox
              size="sm"
              isSelected={checked.has(String(node.id))}
              onChange={(v) => toggleCheck(node.id, v)}
              aria-label={`勾选 ${node.name}`}
            />
          )}
          <span
            className={cx('native-tree-title', onSelect && 'is-clickable')}
            onClick={() => onSelect?.(node)}
          >
            {renderTitle ? renderTitle(node) : node.name}
          </span>
        </div>
        {hasChildren && !isCollapsed && (
          <div className={cx('native-tree-children', showLine && 'with-line')}>
            {children.map((child) => renderNode(child, level + 1))}
          </div>
        )}
      </div>
    );
  };

  return <div className={cx('native-tree', className)}>{nodes.map((n) => renderNode(n, 0))}</div>;
}
