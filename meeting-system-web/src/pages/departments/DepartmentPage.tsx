import { useEffect, useState } from 'react';
import { Button } from '@/components/base/buttons/button';
import { Input } from '@/components/base/input/input';
import { Select, SelectItem } from '@/components/base/select/select';
import {
  Modal, ModalHeader, ModalBody, ModalFooter, AlertDialog,
} from '@/components/base/modal/modal';
import { Chip } from '@/components/base/badges/chip';
import { toast } from '@/components/base/toast/toast';
import { PlusOutlined, EditOutlined, DeleteOutlined } from '@ant-design/icons';
import { NativeTree, type NativeTreeNode } from '@/components/native/NativeTree';
import { NativeFormField } from '@/components/native/NativeFormField';
import { departmentApi } from '@/api/organization';
import { usePermission } from '@/hooks/usePermission';

interface DeptForm {
  name: string;
  code: string;
  level: string;
  parent_id: string;
  sort_order: string;
  is_active: string;
}

const emptyForm: DeptForm = {
  name: '', code: '', level: '1', parent_id: '', sort_order: '0', is_active: 'true',
};

export default function DepartmentPage() {
  const [tree, setTree] = useState<NativeTreeNode[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<any>(null);
  const [form, setForm] = useState<DeptForm>(emptyForm);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [deleteTarget, setDeleteTarget] = useState<any>(null);
  const { canEditDepartments } = usePermission();

  const load = () => departmentApi.tree().then(setTree);
  useEffect(() => { load(); }, []);

  const set = (key: keyof DeptForm, value: string) => {
    setForm((f) => ({ ...f, [key]: value }));
    setErrors((e) => ({ ...e, [key]: '' }));
  };

  const openForm = (record?: any, parentId?: number) => {
    setEditing(record ?? null);
    setErrors({});
    setForm(record ? {
      name: String(record.name ?? ''),
      code: String(record.code ?? ''),
      level: String(record.level ?? 1),
      parent_id: record.parent_id == null ? '' : String(record.parent_id),
      sort_order: String(record.sort_order ?? 0),
      is_active: record.is_active ? 'true' : 'false',
    } : { ...emptyForm, level: parentId ? '4' : '1', parent_id: parentId == null ? '' : String(parentId) });
    setModalOpen(true);
  };

  const submit = async () => {
    const next: Record<string, string> = {};
    if (!form.name.trim()) next.name = '请输入部门名称';
    if (!form.code.trim()) next.code = '请输入部门编码';
    if (Object.keys(next).length) { setErrors(next); return; }
    const payload = {
      name: form.name.trim(),
      code: form.code.trim(),
      level: Number(form.level) || 1,
      parent_id: form.parent_id ? Number(form.parent_id) : null,
      sort_order: Number(form.sort_order) || 0,
      is_active: form.is_active === 'true',
    };
    if (editing) await departmentApi.update(editing.id, payload);
    else await departmentApi.create(payload);
    toast.success(editing ? '修改成功' : '创建成功');
    setModalOpen(false);
    load();
  };

  const descendantCount = (node: NativeTreeNode): number =>
    (node.children ?? []).reduce((sum, child) => sum + 1 + descendantCount(child), 0);

  const renderTitle = (node: NativeTreeNode) => (
    <div className="native-tree-actions">
      <span className="native-tree-label">
        {node.name}
        <Chip color="blue" variant="caption">L{String(node.level ?? '?')}</Chip>
        <span className="text-secondary">[{String(node.code ?? '')}]</span>
      </span>
      {canEditDepartments && (
        <span className="native-tree-btns">
          <Button
            size="xs"
            variant="ghost"
            leadingIcon={PlusOutlined as any}
            onClick={() => openForm(undefined, Number(node.id))}
          >添加子部门</Button>
          <Button
            size="xs"
            variant="ghost"
            iconOnly
            leadingIcon={EditOutlined as any}
            aria-label={`编辑 ${node.name}`}
            onClick={() => openForm(node)}
          />
          <Button
            size="xs"
            variant="ghost"
            iconOnly
            leadingIcon={DeleteOutlined as any}
            aria-label={`删除 ${node.name}`}
            onClick={() => setDeleteTarget(node)}
          />
        </span>
      )}
    </div>
  );

  const deleteMessage = deleteTarget
    ? (() => {
      const cnt = descendantCount(deleteTarget);
      return cnt
        ? `确定删除部门「${deleteTarget.name}」及其下 ${cnt} 个子部门吗？若子树中存在用户、会议或意见记录，将无法删除。`
        : `确定删除部门「${deleteTarget.name}」吗？若存在用户、会议或意见记录，将无法删除。`;
    })()
    : '';

  return (
    <div className="page-card">
      <div className="section-title">部门管理</div>
      <div className="toolbar">
        {canEditDepartments && (
          <Button variant="primary" leadingIcon={PlusOutlined as any} onClick={() => openForm()}>
            添加一级部门
          </Button>
        )}
      </div>
      <div className="native-card native-tree-card">
        {tree.length ? <NativeTree nodes={tree} defaultExpandAll showLine renderTitle={renderTitle} />
          : <div className="native-empty">暂无部门数据</div>}
      </div>

      <Modal
        isOpen={modalOpen}
        onOpenChange={setModalOpen}
        size="md"
        aria-label={editing ? '编辑部门' : '添加部门'}
      >
        <ModalHeader title={editing ? '编辑部门' : '添加部门'} />
        <ModalBody>
          <div className="native-form-grid">
            <NativeFormField label="部门名称" required error={errors.name}>
              <Input value={form.name} onChange={(v) => set('name', v)} placeholder="请输入部门名称" aria-label="部门名称" />
            </NativeFormField>
            <NativeFormField label="部门编码" required error={errors.code}>
              <Input value={form.code} onChange={(v) => set('code', v)} placeholder="如：ROAD_BRIGADE_1" aria-label="部门编码" />
            </NativeFormField>
            <NativeFormField label="层级" required>
              <Select
                aria-label="层级"
                selectedKey={form.level}
                onSelectionChange={(k) => set('level', String(k))}
              >
                {[1, 2, 3, 4].map((v) => <SelectItem key={v} id={String(v)}>{v}级</SelectItem>)}
              </Select>
            </NativeFormField>
            <NativeFormField label="上级部门ID" hint="一级部门留空">
              <Input type="number" value={form.parent_id} onChange={(v) => set('parent_id', v)} placeholder="留空表示一级部门" aria-label="上级部门ID" />
            </NativeFormField>
            <NativeFormField label="排序序号">
              <Input type="number" value={form.sort_order} onChange={(v) => set('sort_order', v)} aria-label="排序序号" />
            </NativeFormField>
            <NativeFormField label="状态">
              <Select
                aria-label="状态"
                selectedKey={form.is_active}
                onSelectionChange={(k) => set('is_active', String(k))}
              >
                <SelectItem id="true">启用</SelectItem>
                <SelectItem id="false">禁用</SelectItem>
              </Select>
            </NativeFormField>
          </div>
        </ModalBody>
        <ModalFooter>
          <Button variant="secondary" onClick={() => setModalOpen(false)}>取消</Button>
          <Button variant="primary" onClick={submit}>保存</Button>
        </ModalFooter>
      </Modal>

      <AlertDialog
        isOpen={!!deleteTarget}
        onOpenChange={(open) => { if (!open) setDeleteTarget(null); }}
        title="确认删除"
        description={deleteMessage}
        confirmLabel="删除"
        cancelLabel="取消"
        onConfirm={async () => {
          if (!deleteTarget) return;
          await departmentApi.remove(Number(deleteTarget.id));
          toast.success('删除成功');
          setDeleteTarget(null);
          load();
        }}
      />
    </div>
  );
}
