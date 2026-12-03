import type { TreeNode } from '@/api/organization';

/** 取某部门及其所有下级部门的 ID（与后端 get_visible_department_ids 的子树规则一致）。 */
export function subtreeDepartmentIds(nodes: TreeNode[], rootId: number | null | undefined): number[] {
  const ids: number[] = [];
  const collect = (node: TreeNode) => {
    ids.push(node.id);
    (node.children ?? []).forEach(collect);
  };
  const find = (items: TreeNode[]): boolean => {
    for (const node of items) {
      if (node.id === rootId) {
        collect(node);
        return true;
      }
      if (node.children?.length && find(node.children)) return true;
    }
    return false;
  };
  find(nodes);
  return ids;
}
