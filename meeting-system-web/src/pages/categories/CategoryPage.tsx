import { useEffect, useState } from 'react';
import { Button } from '@/components/base/buttons/button';
import { Input } from '@/components/base/input/input';
import { Textarea } from '@/components/base/textarea/textarea';
import { Select, SelectItem } from '@/components/base/select/select';
import { Switch } from '@/components/base/switch/switch';
import {
  Table, TableHeader, TableColumn, TableBody, TableRow, TableCell,
} from '@/components/base/table/table';
import {
  Modal, ModalHeader, ModalBody, ModalFooter, AlertDialog,
} from '@/components/base/modal/modal';
import { Chip } from '@/components/base/badges/chip';
import { toast } from '@/components/base/toast/toast';
import { PlusOutlined, EditOutlined, DeleteOutlined, SettingOutlined, ArrowUpOutlined, ArrowDownOutlined } from '@ant-design/icons';
import { NativeTree, type NativeTreeNode } from '@/components/native/NativeTree';
import { NativeFormField } from '@/components/native/NativeFormField';
import { categoryApi, type CategoryField } from '@/api/organization';
import { usePermission } from '@/hooks/usePermission';

const FIELD_TYPES = [
  { value: 'text', label: '单行文本' },
  { value: 'textarea', label: '多行文本' },
  { value: 'date', label: '日期选择' },
  { value: 'file', label: '文件上传' },
  { value: 'select', label: '下拉选择' },
];

interface CategoryForm {
  name: string;
  parent_id: string;
  level: string;
  sort_order: string;
  is_active: string;
}

const emptyForm: CategoryForm = { name: '', parent_id: '', level: '1', sort_order: '0', is_active: 'true' };

interface FieldForm {
  label: string;
  field_type: string;
  optionsText: string;
  required: boolean;
  placeholder: string;
  sort_order: string;
  is_active: boolean;
}

const emptyFieldForm: FieldForm = {
  label: '', field_type: 'text', optionsText: '', required: false, placeholder: '', sort_order: '1', is_active: true,
};

export default function CategoryPage() {
  const [tree, setTree] = useState<NativeTreeNode[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<any>(null);
  const [form, setForm] = useState<CategoryForm>(emptyForm);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [deleteTarget, setDeleteTarget] = useState<any>(null);
  const { canEditCategories } = usePermission();

  // 字段配置
  const [fieldOpen, setFieldOpen] = useState(false);
  const [fieldCategory, setFieldCategory] = useState<NativeTreeNode | null>(null);
  const [fields, setFields] = useState<CategoryField[]>([]);
  const [fieldModalOpen, setFieldModalOpen] = useState(false);
  const [fieldEditingIndex, setFieldEditingIndex] = useState<number | null>(null);
  const [fieldForm, setFieldForm] = useState<FieldForm>(emptyFieldForm);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const load = () => categoryApi.list().then((r: any) => setTree(buildTree(r.items ?? [])));
  useEffect(() => { load(); }, []);

  const buildTree = (items: any[]): NativeTreeNode[] => {
    const map = new Map<number, NativeTreeNode>();
    items.forEach((i) => map.set(i.id, { ...i, children: [] } as NativeTreeNode));
    const roots: NativeTreeNode[] = [];
    items.forEach((i) => {
      const node = map.get(i.id)!;
      if (i.parent_id && map.has(i.parent_id)) map.get(i.parent_id)!.children!.push(node);
      else roots.push(node);
    });
    return roots;
  };

  const set = (key: keyof CategoryForm, value: string) => {
    setForm((f) => ({ ...f, [key]: value }));
    setErrors((e) => ({ ...e, [key]: '' }));
  };

  const openForm = (record?: any, parentId?: number, level = 1) => {
    setEditing(record ?? null);
    setErrors({});
    setForm(record ? {
      name: record.name ?? '',
      parent_id: record.parent_id == null ? '' : String(record.parent_id),
      level: String(record.level ?? 1),
      sort_order: String(record.sort_order ?? 0),
      is_active: record.is_active ? 'true' : 'false',
    } : {
      ...emptyForm,
      parent_id: parentId == null ? '' : String(parentId),
      level: String(parentId ? Math.min(level + 1, 3) : 1),
    });
    setModalOpen(true);
  };

  const submit = async () => {
    const next: Record<string, string> = {};
    if (!form.name.trim()) next.name = '请输入类别名称';
    if (Object.keys(next).length) { setErrors(next); return; }
    const payload = {
      name: form.name.trim(),
      parent_id: form.parent_id ? Number(form.parent_id) : null,
      level: Number(form.level) || 1,
      sort_order: Number(form.sort_order) || 0,
      is_active: form.is_active === 'true',
    };
    if (editing) await categoryApi.update(editing.id, payload);
    else await categoryApi.create(payload);
    toast.success('保存成功');
    setModalOpen(false);
    load();
  };

  const renderTitle = (node: NativeTreeNode) => (
    <div className="native-tree-actions">
      <span className="native-tree-label">
        📂 {node.name}
        <Chip color="blue" variant="caption">L{String(node.level ?? '?')}</Chip>
      </span>
      {canEditCategories && (
        <span className="native-tree-btns">
          {Number(node.level) < 3 && (
            <Button size="xs" variant="ghost" leadingIcon={PlusOutlined as any}
              onClick={() => openForm(undefined, Number(node.id), Number(node.level) || 1)}>添加子类别</Button>
          )}
          <Button size="xs" variant="ghost" leadingIcon={SettingOutlined as any} onClick={() => openFieldConfig(node)}>基础数据</Button>
          <Button size="xs" variant="ghost" iconOnly leadingIcon={EditOutlined as any}
            aria-label={`编辑 ${node.name}`} onClick={() => openForm(node)} />
          <Button size="xs" variant="ghost" iconOnly leadingIcon={DeleteOutlined as any}
            aria-label={`删除 ${node.name}`} onClick={() => setDeleteTarget(node)} />
        </span>
      )}
    </div>
  );

  // ===== 字段配置 =====
  const openFieldConfig = async (node: NativeTreeNode) => {
    setFieldCategory(node);
    setFields([]);
    setFieldEditingIndex(null);
    setFieldOpen(true);
    const rows: any = await categoryApi.fields(Number(node.id));
    setFields(Array.isArray(rows) ? rows : []);
  };

  const setField = <K extends keyof FieldForm>(key: K, value: FieldForm[K]) => {
    setFieldForm((f) => ({ ...f, [key]: value }));
    setFieldErrors((e) => ({ ...e, [key]: '' }));
  };

  const openFieldForm = (index?: number) => {
    setFieldEditingIndex(index ?? null);
    setFieldErrors({});
    const row = index !== undefined ? fields[index] : null;
    setFieldForm(row ? {
      label: row.label,
      field_type: row.field_type,
      optionsText: (row.options ?? []).join('\n'),
      required: row.required,
      placeholder: row.placeholder ?? '',
      sort_order: String(row.sort_order ?? 1),
      is_active: row.is_active,
    } : { ...emptyFieldForm, sort_order: String(fields.length + 1) });
    setFieldModalOpen(true);
  };

  const submitField = async () => {
    const next: Record<string, string> = {};
    if (!fieldForm.label.trim()) next.label = '请输入字段名称';
    if (fieldForm.field_type === 'select' && !fieldForm.optionsText.trim()) next.optionsText = '请填写至少两个选项';
    if (Object.keys(next).length) { setFieldErrors(next); return; }
    const original = fieldEditingIndex !== null ? fields[fieldEditingIndex] : null;
    const item: CategoryField = {
      id: original?.id,
      field_key: original?.field_key ?? '',
      label: fieldForm.label.trim(),
      field_type: fieldForm.field_type as CategoryField['field_type'],
      options: fieldForm.field_type === 'select'
        ? fieldForm.optionsText.split('\n').map((s) => s.trim()).filter(Boolean)
        : [],
      required: fieldForm.required,
      placeholder: fieldForm.placeholder || null,
      sort_order: Number(fieldForm.sort_order) || 0,
      is_active: fieldForm.is_active,
    };
    setFields((prev) => {
      const arr = [...prev];
      if (fieldEditingIndex !== null) arr[fieldEditingIndex] = item;
      else arr.push(item);
      return arr;
    });
    setFieldModalOpen(false);
    toast.success('字段已添加，点击下方「保存字段配置」生效');
  };

  const removeField = (index: number) => setFields((prev) => prev.filter((_, i) => i !== index));
  const moveField = (index: number, delta: number) => {
    setFields((prev) => {
      const target = index + delta;
      if (target < 0 || target >= prev.length) return prev;
      const arr = [...prev];
      [arr[index], arr[target]] = [arr[target], arr[index]];
      return arr.map((f, i) => ({ ...f, sort_order: i + 1 }));
    });
  };

  const saveAllFields = async () => {
    if (!fieldCategory) return;
    const payload = fields.map((f, i) => ({ ...f, sort_order: i + 1 }));
    await categoryApi.saveFields(Number(fieldCategory.id), payload);
    const rows: any = await categoryApi.fields(Number(fieldCategory.id));
    setFields(Array.isArray(rows) ? rows : []);
    toast.success('基础数据字段配置已保存');
    setFieldOpen(false);
  };

  return (
    <div className="page-card">
      <div className="section-title">会议类别管理</div>
      <div className="toolbar">
        {canEditCategories && (
          <Button variant="primary" leadingIcon={PlusOutlined as any} onClick={() => openForm()}>添加一级类别</Button>
        )}
        <span className="text-secondary">在类别节点上点击「基础数据」可配置该类别的动态字段</span>
      </div>
      <div className="native-card native-tree-card">
        {tree.length ? <NativeTree nodes={tree} defaultExpandAll showLine renderTitle={renderTitle} />
          : <div className="native-empty">暂无类别数据</div>}
      </div>

      {/* 类别增删改 */}
      <Modal isOpen={modalOpen} onOpenChange={setModalOpen} size="md" aria-label={editing ? '编辑会议类别' : '添加会议类别'}>
        <ModalHeader title={editing ? '编辑会议类别' : '添加会议类别'} />
        <ModalBody>
          <div className="native-form-grid">
            <NativeFormField label="类别名称" required error={errors.name}>
              <Input value={form.name} onChange={(v) => set('name', v)} maxLength={100} aria-label="类别名称" />
            </NativeFormField>
            <NativeFormField label="上级类别ID" hint="一级类别留空；推荐从树节点「添加子类别」进入">
              <Input type="number" value={form.parent_id} onChange={(v) => set('parent_id', v)} placeholder="留空表示一级类别" aria-label="上级类别ID" />
            </NativeFormField>
            <NativeFormField label="层级">
              <Select aria-label="层级" selectedKey={form.level} onSelectionChange={(k) => set('level', String(k))}>
                {[1, 2, 3].map((v) => <SelectItem key={v} id={String(v)}>{v}级</SelectItem>)}
              </Select>
            </NativeFormField>
            <NativeFormField label="排序序号">
              <Input type="number" value={form.sort_order} onChange={(v) => set('sort_order', v)} aria-label="排序序号" />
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

      {/* 字段配置 */}
      <Modal isOpen={fieldOpen} onOpenChange={setFieldOpen} size="xl" aria-label={`基础数据字段配置 — ${fieldCategory?.name ?? ''}`}>
        <ModalHeader
          title={`基础数据字段配置 — ${fieldCategory?.name ?? ''}`}
          description="配置后，发起该类别会议时「基础信息」区将按此处定义的字段动态生成，替代原有固定字段。文件类型字段的附件会随会议一起保存。"
        />
        <ModalBody>
          <div className="native-table-wrap">
            <Table aria-label="字段配置" size="sm">
              <TableHeader>
                <TableColumn>排序</TableColumn>
                <TableColumn isRowHeader>字段名称</TableColumn>
                <TableColumn>类型</TableColumn>
                <TableColumn>必填</TableColumn>
                <TableColumn>状态</TableColumn>
                <TableColumn>操作</TableColumn>
              </TableHeader>
              <TableBody>
                {fields.map((f, i) => (
                  <TableRow key={f.field_key || `new-${i}`}>
                    <TableCell>
                      <span className="native-row-actions">
                        <Button size="xs" variant="ghost" iconOnly leadingIcon={ArrowUpOutlined as any}
                          aria-label="上移" disabled={i === 0} onClick={() => moveField(i, -1)} />
                        <Button size="xs" variant="ghost" iconOnly leadingIcon={ArrowDownOutlined as any}
                          aria-label="下移" disabled={i === fields.length - 1} onClick={() => moveField(i, 1)} />
                      </span>
                    </TableCell>
                    <TableCell>
                      <span className="native-cell-stack">
                        {f.label}
                        {f.placeholder && <span className="text-secondary">{f.placeholder}</span>}
                      </span>
                    </TableCell>
                    <TableCell>
                      <Chip color="blue" variant="caption">{FIELD_TYPES.find((t) => t.value === f.field_type)?.label ?? f.field_type}</Chip>
                    </TableCell>
                    <TableCell>
                      <Chip color={f.required ? 'rose' : 'neutral'} variant="caption">{f.required ? '必填' : '选填'}</Chip>
                    </TableCell>
                    <TableCell>
                      <Chip color={f.is_active ? 'lime' : 'neutral'} variant="caption">{f.is_active ? '启用' : '停用'}</Chip>
                    </TableCell>
                    <TableCell>
                      <span className="native-row-actions">
                        <Button size="xs" variant="ghost" leadingIcon={EditOutlined as any} onClick={() => openFieldForm(i)}>编辑</Button>
                        <Button size="xs" variant="ghost" leadingIcon={DeleteOutlined as any} onClick={() => removeField(i)}>删除</Button>
                      </span>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            {!fields.length && <div className="native-empty">尚未配置字段，点击下方「添加字段」</div>}
          </div>
        </ModalBody>
        <ModalFooter>
          <Button variant="secondary" onClick={() => setFieldOpen(false)}>取消</Button>
          {canEditCategories && (
            <>
              <Button variant="secondary" leadingIcon={PlusOutlined as any} onClick={() => openFieldForm()}>添加字段</Button>
              <Button variant="primary" onClick={saveAllFields}>保存字段配置</Button>
            </>
          )}
        </ModalFooter>
      </Modal>

      {/* 字段增改 */}
      <Modal isOpen={fieldModalOpen} onOpenChange={setFieldModalOpen} size="md" aria-label={fieldEditingIndex !== null ? '编辑字段' : '添加字段'}>
        <ModalHeader title={fieldEditingIndex !== null ? '编辑字段' : '添加字段'} />
        <ModalBody>
          <div className="native-form-grid">
            <NativeFormField label="字段名称" required error={fieldErrors.label}>
              <Input value={fieldForm.label} onChange={(v) => setField('label', v)} maxLength={100} placeholder="如：建筑名称" aria-label="字段名称" />
            </NativeFormField>
            <NativeFormField label="控件类型" required>
              <Select
                aria-label="控件类型"
                selectedKey={fieldForm.field_type}
                onSelectionChange={(k) => setField('field_type', String(k))}
              >
                {FIELD_TYPES.map((t) => <SelectItem key={t.value} id={t.value}>{t.label}</SelectItem>)}
              </Select>
            </NativeFormField>
            {fieldForm.field_type === 'select' && (
              <NativeFormField label="下拉选项" required error={fieldErrors.optionsText} hint="每行一个选项">
                <Textarea value={fieldForm.optionsText} onChange={(v) => setField('optionsText', v)} rows={4} placeholder={'选项一\n选项二\n选项三'} aria-label="下拉选项" />
              </NativeFormField>
            )}
            <NativeFormField label="提示文字">
              <Input value={fieldForm.placeholder} onChange={(v) => setField('placeholder', v)} maxLength={200} aria-label="提示文字" />
            </NativeFormField>
            <NativeFormField label="是否必填">
              <Switch isSelected={fieldForm.required} onChange={(v) => setField('required', v)} aria-label="是否必填" />
            </NativeFormField>
            <NativeFormField label="排序序号">
              <Input type="number" value={fieldForm.sort_order} onChange={(v) => setField('sort_order', v)} aria-label="排序序号" />
            </NativeFormField>
            <NativeFormField label="启用">
              <Switch isSelected={fieldForm.is_active} onChange={(v) => setField('is_active', v)} aria-label="启用" />
            </NativeFormField>
          </div>
        </ModalBody>
        <ModalFooter>
          <Button variant="secondary" onClick={() => setFieldModalOpen(false)}>取消</Button>
          <Button variant="primary" onClick={submitField}>确定</Button>
        </ModalFooter>
      </Modal>

      <AlertDialog
        isOpen={!!deleteTarget}
        onOpenChange={(open) => { if (!open) setDeleteTarget(null); }}
        title="确认删除"
        description={deleteTarget ? `确定删除类别「${deleteTarget.name}」吗？将连同其所有子类别及基础数据字段一并删除；已被会议使用时无法删除。` : ''}
        confirmLabel="删除"
        cancelLabel="取消"
        onConfirm={async () => {
          if (!deleteTarget) return;
          await categoryApi.remove(Number(deleteTarget.id));
          toast.success('删除成功');
          setDeleteTarget(null);
          load();
        }}
      />
    </div>
  );
}
