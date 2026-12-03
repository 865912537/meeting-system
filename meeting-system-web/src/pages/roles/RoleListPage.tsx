import { useEffect, useState } from 'react';
import { Button } from '@/components/base/buttons/button';
import { Input } from '@/components/base/input/input';
import { Textarea } from '@/components/base/textarea/textarea';
import { Select, SelectItem } from '@/components/base/select/select';
import { Switch } from '@/components/base/switch/switch';
import { Checkbox } from '@/components/base/checkbox/checkbox';
import {
  Table, TableHeader, TableColumn, TableBody, TableRow, TableCell,
} from '@/components/base/table/table';
import {
  Modal, ModalHeader, ModalBody, ModalFooter, AlertDialog,
} from '@/components/base/modal/modal';
import { Chip } from '@/components/base/badges/chip';
import { toast } from '@/components/base/toast/toast';
import { PlusOutlined, EditOutlined, DeleteOutlined, SafetyCertificateOutlined } from '@ant-design/icons';
import { NativeTree, type NativeTreeNode } from '@/components/native/NativeTree';
import { NativeFormField } from '@/components/native/NativeFormField';
import { roleApi } from '@/api/organization';
import { usePermission } from '@/hooks/usePermission';

interface RoleForm {
  name: string;
  code: string;
  description: string;
  is_dept_leader: boolean;
  is_meeting_leader: boolean;
  is_active: string;
}

const emptyForm: RoleForm = {
  name: '', code: '', description: '', is_dept_leader: false, is_meeting_leader: false, is_active: 'true',
};

export default function RoleListPage() {
  const [items, setItems] = useState<any[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [permOpen, setPermOpen] = useState(false);
  const [editing, setEditing] = useState<any>(null);
  const [form, setForm] = useState<RoleForm>(emptyForm);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [checkedKeys, setCheckedKeys] = useState<Array<number | string>>([]);
  const [permTree, setPermTree] = useState<NativeTreeNode[]>([]);
  const [deleteTarget, setDeleteTarget] = useState<any>(null);
  const { isSuperAdmin, canEditRoles } = usePermission();
  const isBuiltInRole = (row?: any) => !!row && ['system_admin', 'admin'].includes(row.code);
  const canManage = (row?: any) => canEditRoles && (isSuperAdmin || !isBuiltInRole(row));

  const load = () => roleApi.list().then((r: any) => setItems(r.items ?? []));
  useEffect(() => {
    load();
    roleApi.permissionTree().then((rows: NativeTreeNode[]) => setPermTree(
      rows.map((n) => ({ ...n, name: `${n.name}（${n.code ?? ''}）` })),
    ));
  }, []);

  const set = <K extends keyof RoleForm>(key: K, value: RoleForm[K]) => {
    setForm((f) => ({ ...f, [key]: value }));
    setErrors((e) => ({ ...e, [key]: '' }));
  };

  const openForm = (record?: any) => {
    setEditing(record ?? null);
    setErrors({});
    setForm(record ? {
      name: record.name ?? '',
      code: record.code ?? '',
      description: record.description ?? '',
      is_dept_leader: !!record.is_dept_leader,
      is_meeting_leader: !!record.is_meeting_leader,
      is_active: record.is_active ? 'true' : 'false',
    } : { ...emptyForm });
    setModalOpen(true);
  };

  const submit = async () => {
    const next: Record<string, string> = {};
    if (!form.name.trim()) next.name = '请输入角色名';
    if (!form.code.trim()) next.code = '请输入角色编码';
    if (Object.keys(next).length) { setErrors(next); return; }
    const payload = {
      name: form.name.trim(),
      code: form.code.trim(),
      description: form.description.trim(),
      is_dept_leader: form.is_dept_leader,
      is_meeting_leader: form.is_meeting_leader,
      is_active: form.is_active === 'true',
    };
    if (editing) await roleApi.update(editing.id, payload);
    else await roleApi.create(payload);
    toast.success('保存成功');
    setModalOpen(false);
    load();
  };

  const openPermissions = async (record: any) => {
    setEditing(record);
    const ids: any[] = await roleApi.permissions(record.id);
    setCheckedKeys(ids.map((p: any) => p.id));
    setPermOpen(true);
  };

  const savePermissions = async () => {
    if (!editing) return;
    await roleApi.setPermissions(editing.id, checkedKeys.map(Number));
    toast.success('权限设置成功');
    setPermOpen(false);
    load();
  };

  const countNodes = (nodes: NativeTreeNode[]): number =>
    nodes.reduce((sum, n) => sum + 1 + (n.children ? countNodes(n.children) : 0), 0);
  const allKeys = (nodes: NativeTreeNode[]): Array<number | string> =>
    nodes.flatMap((n) => [n.id, ...(n.children ? allKeys(n.children) : [])]);
  const permTotal = countNodes(permTree);

  return (
    <div className="page-card">
      <div className="section-title">角色管理</div>
      <div className="toolbar">
        {canEditRoles && (
          <Button variant="primary" leadingIcon={PlusOutlined as any} onClick={() => openForm()}>添加角色</Button>
        )}
      </div>

      <div className="native-table-wrap">
        <Table aria-label="角色列表" size="sm">
          <TableHeader>
            <TableColumn isRowHeader>角色名</TableColumn>
            <TableColumn>角色编码</TableColumn>
            <TableColumn>描述</TableColumn>
            <TableColumn>部门负责人</TableColumn>
            <TableColumn>参会负责人</TableColumn>
            <TableColumn>用户数</TableColumn>
            <TableColumn>状态</TableColumn>
            <TableColumn>操作</TableColumn>
          </TableHeader>
          <TableBody>
            {items.map((row) => (
              <TableRow key={row.id}>
                <TableCell>{row.name}</TableCell>
                <TableCell>{row.code}</TableCell>
                <TableCell>{row.description || '-'}</TableCell>
                <TableCell>
                  <Chip color={row.is_dept_leader ? 'yellow' : 'neutral'} variant="caption">{row.is_dept_leader ? '是' : '否'}</Chip>
                </TableCell>
                <TableCell>
                  <Chip color={row.is_meeting_leader ? 'yellow' : 'neutral'} variant="caption">{row.is_meeting_leader ? '是' : '否'}</Chip>
                </TableCell>
                <TableCell>{row.user_count ?? 0}</TableCell>
                <TableCell>
                  <Chip color={row.is_active ? 'lime' : 'neutral'} variant="caption">{row.is_active ? '启用' : '禁用'}</Chip>
                </TableCell>
                <TableCell>
                  <span className="native-row-actions">
                    {canManage(row) && (
                      <Button size="xs" variant="ghost" leadingIcon={SafetyCertificateOutlined as any} onClick={() => openPermissions(row)}>权限</Button>
                    )}
                    {canManage(row) && (
                      <Button size="xs" variant="ghost" leadingIcon={EditOutlined as any} onClick={() => openForm(row)}>编辑</Button>
                    )}
                    {canManage(row) && (
                      <Button size="xs" variant="ghost" leadingIcon={DeleteOutlined as any} onClick={() => setDeleteTarget(row)}>删除</Button>
                    )}
                  </span>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {!items.length && <div className="native-empty">暂无角色数据</div>}
      </div>

      <Modal isOpen={modalOpen} onOpenChange={setModalOpen} size="md" aria-label={editing ? '编辑角色' : '添加角色'}>
        <ModalHeader title={editing ? '编辑角色' : '添加角色'} />
        <ModalBody>
          <div className="native-form-grid">
            <NativeFormField label="角色名" required error={errors.name}>
              <Input value={form.name} onChange={(v) => set('name', v)} aria-label="角色名" />
            </NativeFormField>
            <NativeFormField label="角色编码" required error={errors.code}>
              <Input value={form.code} onChange={(v) => set('code', v)} aria-label="角色编码" />
            </NativeFormField>
            <NativeFormField label="描述" className="native-field-full">
              <Textarea value={form.description} onChange={(v) => set('description', v)} rows={2} aria-label="描述" />
            </NativeFormField>
            <NativeFormField label="部门负责人角色">
              <Switch isSelected={form.is_dept_leader} onChange={(v) => set('is_dept_leader', v)} aria-label="部门负责人角色">
                拥有该角色的用户即为其所在部门的负责人
              </Switch>
            </NativeFormField>
            <NativeFormField label="参会负责人角色">
              <Switch isSelected={form.is_meeting_leader} onChange={(v) => set('is_meeting_leader', v)} aria-label="参会负责人角色">
                拥有该角色的用户可被选为会议参会负责人
              </Switch>
            </NativeFormField>
            <NativeFormField label="状态">
              <Select aria-label="状态" selectedKey={form.is_active} onSelectionChange={(k) => set('is_active', String(k))}>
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

      <Modal isOpen={permOpen} onOpenChange={setPermOpen} size="md" aria-label={`配置角色权限 — ${editing?.name ?? ''}`}>
        <ModalHeader title={`配置角色权限 — ${editing?.name ?? ''}`} description="勾选该角色可使用的功能权限（父子独立）" />
        <ModalBody>
          {canManage(editing) ? (
            <div className="native-perm-editor">
              <div className="native-perm-toolbar">
                <Checkbox
                  size="sm"
                  isSelected={checkedKeys.length === permTotal && permTotal > 0}
                  isIndeterminate={checkedKeys.length > 0 && checkedKeys.length < permTotal}
                  onChange={(v) => setCheckedKeys(v ? allKeys(permTree) : [])}
                >
                  全选（{checkedKeys.length} / {permTotal}）
                </Checkbox>
              </div>
              <NativeTree
                nodes={permTree}
                defaultExpandAll
                checkable
                checkedKeys={checkedKeys}
                onCheck={setCheckedKeys}
              />
            </div>
          ) : (
            <div className="native-empty">仅系统管理员可修改角色权限</div>
          )}
        </ModalBody>
        <ModalFooter>
          <Button variant="secondary" onClick={() => setPermOpen(false)}>取消</Button>
          <Button variant="primary" onClick={savePermissions} disabled={!canManage(editing)}>保存权限</Button>
        </ModalFooter>
      </Modal>

      <AlertDialog
        isOpen={!!deleteTarget}
        onOpenChange={(open) => { if (!open) setDeleteTarget(null); }}
        title="确认删除"
        description={deleteTarget ? `确定删除角色「${deleteTarget.name}」吗？` : ''}
        confirmLabel="删除"
        cancelLabel="取消"
        onConfirm={async () => {
          if (!deleteTarget) return;
          await roleApi.remove(deleteTarget.id);
          toast.success('删除成功');
          setDeleteTarget(null);
          load();
        }}
      />
    </div>
  );
}
