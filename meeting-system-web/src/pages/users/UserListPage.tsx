import { useCallback, useEffect, useState } from 'react';
import { Button } from '@/components/base/buttons/button';
import { Input } from '@/components/base/input/input';
import { Select, SelectItem } from '@/components/base/select/select';
import {
  Table, TableHeader, TableColumn, TableBody, TableRow, TableCell,
} from '@/components/base/table/table';
import {
  Modal, ModalHeader, ModalBody, ModalFooter, AlertDialog,
} from '@/components/base/modal/modal';
import { Chip } from '@/components/base/badges/chip';
import { toast } from '@/components/base/toast/toast';
import { PlusOutlined, EditOutlined, DeleteOutlined } from '@ant-design/icons';
import { NativeTreeSelect, NativeMultiSelect } from '@/components/native/NativeSelect';
import { NativeFormField } from '@/components/native/NativeFormField';
import { departmentApi, roleApi, userApi, type UserItem } from '@/api/organization';
import type { NativeTreeNode } from '@/components/native/NativeTree';
import { usePermission } from '@/hooks/usePermission';

interface UserForm {
  username: string;
  real_name: string;
  password: string;
  department_id: string;
  role_ids: string[];
  phone: string;
  is_active: string;
}

const emptyForm: UserForm = {
  username: '', real_name: '', password: '', department_id: '', role_ids: [], phone: '', is_active: 'true',
};

export default function UserListPage() {
  const [items, setItems] = useState<UserItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [keyword, setKeyword] = useState('');
  const [searchText, setSearchText] = useState('');
  const [deptTree, setDeptTree] = useState<NativeTreeNode[]>([]);
  const [roles, setRoles] = useState<any[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<UserItem | null>(null);
  const [form, setForm] = useState<UserForm>(emptyForm);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [deleteTarget, setDeleteTarget] = useState<UserItem | null>(null);
  const { isSuperAdmin, canEditUsers } = usePermission();
  const isBuiltIn = (row?: UserItem | null) => !!row
    && (row.is_super_admin === true || (row.id === 1 && row.username === 'admin'));
  const builtInEditing = isBuiltIn(editing);

  const load = useCallback(async () => {
    const result = await userApi.list({ page, page_size: 20, keyword });
    setItems(result.items);
    setTotal(result.total);
  }, [page, keyword]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    departmentApi.tree(true).then(setDeptTree);
    roleApi.list().then((r: any) => setRoles(r.items ?? []));
  }, []);

  const set = <K extends keyof UserForm>(key: K, value: UserForm[K]) => {
    setForm((f) => ({ ...f, [key]: value }));
    setErrors((e) => ({ ...e, [key]: '' }));
  };

  const openForm = (record?: UserItem) => {
    setEditing(record ?? null);
    setErrors({});
    setForm(record ? {
      username: record.username ?? '',
      real_name: record.real_name ?? '',
      password: '',
      department_id: record.department_id == null ? '' : String(record.department_id),
      role_ids: (record.role_ids?.length ? record.role_ids : (record.role_id ? [record.role_id] : [])).map(String),
      phone: record.phone ?? '',
      is_active: record.is_active ? 'true' : 'false',
    } : { ...emptyForm });
    setModalOpen(true);
  };

  const submit = async () => {
    const next: Record<string, string> = {};
    if (!builtInEditing && !form.username.trim()) next.username = '请输入用户名';
    if (!form.real_name.trim()) next.real_name = '请输入真实姓名';
    if (!editing && form.password.length < 6) next.password = '密码至少6位';
    if (!form.department_id) next.department_id = '请选择部门';
    if (!builtInEditing && !form.role_ids.length) next.role_ids = '请至少选择一个角色';
    if (!form.phone.trim()) next.phone = '请输入电话';
    if (Object.keys(next).length) { setErrors(next); return; }

    const payload: Record<string, unknown> = {
      real_name: form.real_name.trim(),
      department_id: Number(form.department_id),
      phone: form.phone.trim(),
    };
    if (!builtInEditing) {
      payload.username = form.username.trim();
      payload.role_ids = form.role_ids.map(Number);
      payload.is_active = form.is_active === 'true';
    }
    if (!editing || form.password) payload.password = form.password;

    if (editing) await userApi.update(editing.id, payload);
    else await userApi.create(payload);
    toast.success(editing ? '用户修改成功' : '用户创建成功');
    setModalOpen(false);
    load();
  };

  const doSearch = () => { setKeyword(searchText); setPage(1); };
  const totalPages = Math.max(1, Math.ceil(total / 20));

  const roleOptions = roles
    .filter((r) => isSuperAdmin || r.code !== 'system_admin')
    .map((r) => ({ value: r.id, label: r.name }));

  return (
    <div className="page-card">
      <div className="section-title">用户管理</div>
      <div className="toolbar">
        <Input
          value={searchText}
          onChange={setSearchText}
          placeholder="搜索用户名/姓名"
          aria-label="搜索用户名/姓名"
          className="native-toolbar-search"
          onKeyDown={(e: any) => { if (e.key === 'Enter') doSearch(); }}
        />
        <Button variant="secondary" onClick={doSearch}>查询</Button>
        {canEditUsers && (
          <Button variant="primary" leadingIcon={PlusOutlined as any} onClick={() => openForm()}>添加用户</Button>
        )}
      </div>

      <div className="native-table-wrap">
        <Table aria-label="用户列表" size="sm">
          <TableHeader>
            <TableColumn isRowHeader>用户名</TableColumn>
            <TableColumn>真实姓名</TableColumn>
            <TableColumn>所属部门</TableColumn>
            <TableColumn>角色</TableColumn>
            <TableColumn>电话</TableColumn>
            <TableColumn>状态</TableColumn>
            <TableColumn>操作</TableColumn>
          </TableHeader>
          <TableBody>
            {items.map((row) => {
              const rowRoles = row.roles?.length ? row.roles : (row.role ? [row.role] : []);
              return (
                <TableRow key={row.id}>
                  <TableCell>
                    <span className="native-cell-stack">
                      {row.username}
                      {isBuiltIn(row) && <Chip color="yellow" variant="caption">超级管理员</Chip>}
                    </span>
                  </TableCell>
                  <TableCell>{row.real_name}</TableCell>
                  <TableCell>{row.department?.name ?? row.department_name ?? '-'}</TableCell>
                  <TableCell>
                    <span className="native-cell-wrap">
                      {rowRoles.length
                        ? rowRoles.map((r) => <Chip key={r.id} color="blue" variant="caption">{r.name}</Chip>)
                        : '-'}
                    </span>
                  </TableCell>
                  <TableCell>{row.phone}</TableCell>
                  <TableCell>
                    <Chip color={row.is_active ? 'lime' : 'neutral'} variant="caption">
                      {row.is_active ? '启用' : '禁用'}
                    </Chip>
                  </TableCell>
                  <TableCell>
                    <span className="native-row-actions">
                      {canEditUsers && (!isBuiltIn(row) || isSuperAdmin) && (
                        <Button size="xs" variant="ghost" leadingIcon={EditOutlined as any} onClick={() => openForm(row)}>编辑</Button>
                      )}
                      {canEditUsers && !isBuiltIn(row) && (
                        <Button size="xs" variant="ghost" leadingIcon={DeleteOutlined as any} onClick={() => setDeleteTarget(row)}>删除</Button>
                      )}
                    </span>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
        {!items.length && <div className="native-empty">暂无用户数据</div>}
      </div>
      <div className="native-pager">
        <Button variant="secondary" size="small" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>上一页</Button>
        <span>{page} / {totalPages}　共 {total} 条</span>
        <Button variant="secondary" size="small" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>下一页</Button>
      </div>

      <Modal isOpen={modalOpen} onOpenChange={setModalOpen} size="lg" aria-label={editing ? '编辑用户' : '添加用户'}>
        <ModalHeader title={editing ? '编辑用户' : '添加用户'} />
        <ModalBody>
          <div className="native-form-grid">
            <NativeFormField label="用户名" required error={errors.username} hint={builtInEditing ? '内置超级管理员用户名不可修改' : undefined}>
              <Input value={form.username} onChange={(v) => set('username', v)} isDisabled={builtInEditing} maxLength={50} aria-label="用户名" />
            </NativeFormField>
            <NativeFormField label="真实姓名" required error={errors.real_name}>
              <Input value={form.real_name} onChange={(v) => set('real_name', v)} aria-label="真实姓名" />
            </NativeFormField>
            <NativeFormField label={editing ? '新密码（不填则不修改）' : '密码'} required={!editing} error={errors.password}>
              <Input type="password" value={form.password} onChange={(v) => set('password', v)} maxLength={72} placeholder={editing ? '不填则不修改' : '至少6位'} aria-label="密码" />
            </NativeFormField>
            <NativeFormField label="所属部门" required error={errors.department_id}>
              <NativeTreeSelect nodes={deptTree} value={form.department_id || null} onChange={(v) => set('department_id', v == null ? '' : String(v))} placeholder="请选择部门" />
            </NativeFormField>
            <NativeFormField label="角色" required error={errors.role_ids} hint={builtInEditing ? '内置超级管理员的角色不可修改' : '可多选'}>
              <NativeMultiSelect
                options={roleOptions}
                value={form.role_ids}
                onChange={(v) => set('role_ids', v.map(String))}
                disabled={builtInEditing}
              />
            </NativeFormField>
            <NativeFormField label="电话" required error={errors.phone}>
              <Input value={form.phone} onChange={(v) => set('phone', v)} aria-label="电话" />
            </NativeFormField>
            <NativeFormField label="状态" hint={builtInEditing ? '内置超级管理员不可禁用' : undefined}>
              <Select
                aria-label="状态"
                isDisabled={builtInEditing}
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
        description={deleteTarget ? `确定删除用户「${deleteTarget.real_name}」吗？已被会议、参会人员或意见记录引用的用户无法删除，可改为「禁用」。` : ''}
        confirmLabel="删除"
        cancelLabel="取消"
        onConfirm={async () => {
          if (!deleteTarget) return;
          await userApi.remove(deleteTarget.id);
          toast.success('删除成功');
          setDeleteTarget(null);
          load();
        }}
      />
    </div>
  );
}
