import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Button } from '@/components/base/buttons/button';
import { Input } from '@/components/base/input/input';
import { Textarea } from '@/components/base/textarea/textarea';
import { Select, SelectItem } from '@/components/base/select/select';
import { Chip } from '@/components/base/badges/chip';
import { toast } from '@/components/base/toast/toast';
import { AlertDialog } from '@/components/base/modal/modal';
import {
  ArrowLeftOutlined, ClockCircleOutlined, SaveOutlined, UploadOutlined, DeleteOutlined,
} from '@ant-design/icons';
import { meetingApi } from '@/api/meetings';
import { categoryApi, departmentApi, type TreeNode, type CategoryField } from '@/api/organization';
import { subtreeDepartmentIds } from '@/utils/department';
import { draftApi, AUTO_SAVE_INTERVAL_MS, type MeetingDraft } from '@/api/drafts';
import { attachmentApi } from '@/api/opinions';
import UserSelect from '@/components/UserSelect';
import DeptSelect from '@/components/DeptSelect';
import DateTimePicker from '@/components/DateTimePicker';
import FileUpload from '@/components/FileUpload';
import { NativeFormField } from '@/components/native/NativeFormField';
import { usePermission } from '@/hooks/usePermission';

type Mode = 'create' | 'supplement' | 'edit';

interface FormValues {
  title: string;
  start: string;
  end: string;
  location: string;
  review_unit: string;
  liaison: string;
  assigned_leader: string;
  category_id: number | null;
  supplement_reason: string;
  leader_ids: number[];
  member_ids: number[];
  member_dept_ids: number[];
  custom: Record<string, any>;
}

const emptyValues: FormValues = {
  title: '', start: '', end: '', location: '', review_unit: '', liaison: '', assigned_leader: '',
  category_id: null, supplement_reason: '', leader_ids: [], member_ids: [], member_dept_ids: [], custom: {},
};

function findCategoryName(nodes: TreeNode[], id: number | null): string {
  if (!id) return '';
  for (const n of nodes) {
    if (n.id === id) return n.name;
    const found = n.children ? findCategoryName(n.children, id) : '';
    if (found) return found;
  }
  return '';
}

/** 编辑回填：ISO 日期 → datetime-local 字符串 */
function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
function toDateInput(v: string | null | undefined): string {
  if (!v) return '';
  return String(v).slice(0, 10);
}

export default function MeetingFormPage({ mode }: { mode: Mode }) {
  const { user } = usePermission();
  const [values, setValues] = useState<FormValues>(emptyValues);
  const [categories, setCategories] = useState<TreeNode[]>([]);
  const [customFields, setCustomFields] = useState<CategoryField[]>([]);
  const [deptTree, setDeptTree] = useState<TreeNode[]>([]);
  const [noFieldCategoryName, setNoFieldCategoryName] = useState<string>('');
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [editId, setEditId] = useState<number | null>(null);
  const [projectId, setProjectId] = useState<number | null>(null);
  const [fieldFiles, setFieldFiles] = useState<Record<string, any[]>>({});
  const [pendingFiles, setPendingFiles] = useState<Record<string, File[]>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [lastSavedAt, setLastSavedAt] = useState<string | null>(null);
  const [savingDraft, setSavingDraft] = useState(false);
  const [draftPrompt, setDraftPrompt] = useState<MeetingDraft | null>(null);
  const navigate = useNavigate();
  const params = useParams();
  const draftCheckedRef = useRef(false);
  const savingRef = useRef(false);
  const draftContextRef = useRef({ mode, editId, customFields, categoryId: values.category_id, values });
  useEffect(() => {
    draftContextRef.current = { mode, editId, customFields, categoryId: values.category_id, values };
  }, [mode, editId, customFields, values]);

  const isSupplement = mode === 'supplement';
  const title = mode === 'create' ? '发起会议' : isSupplement ? '会议补录' : '编辑会议';

  const set = <K extends keyof FormValues>(key: K, value: FormValues[K]) => {
    setValues((v) => ({ ...v, [key]: value }));
    setErrors((e) => ({ ...e, [key]: '' }));
  };
  const setCustom = (fieldKey: string, value: any) => {
    setValues((v) => ({ ...v, custom: { ...v.custom, [fieldKey]: value } }));
    setErrors((e) => ({ ...e, [fieldKey]: '' }));
  };

  // 草稿保存：日期已是字符串，无需 dayjs 转换
  const saveDraft = useCallback(async (silent = false) => {
    if (savingRef.current) return;
    const ctx = draftContextRef.current;
    const v = ctx.values;
    const form_data: Record<string, any> = {
      title: v.title, start: v.start, end: v.end, location: v.location, review_unit: v.review_unit,
      liaison: v.liaison, assigned_leader: v.assigned_leader, supplement_reason: v.supplement_reason,
      leader_ids: v.leader_ids, member_ids: v.member_ids, member_dept_ids: v.member_dept_ids,
      ...v.custom,
    };
    const meaningful = Object.entries(form_data).some(([k, val]) =>
      k !== 'leader_ids' && k !== 'member_ids' && k !== 'member_dept_ids' && val !== '' && val != null);
    if (silent && !meaningful) return;
    savingRef.current = true;
    setSavingDraft(true);
    try {
      const saved: any = await draftApi.save({
        mode: ctx.mode,
        edit_id: ctx.mode === 'edit' ? ctx.editId : null,
        category_id: ctx.categoryId,
        form_data,
        custom_fields: ctx.customFields.map(({ value: _value, ...rest }) => rest),
      });
      setLastSavedAt(saved?.updated_at ?? new Date().toISOString());
      if (!silent) toast.success('草稿已保存，可随时继续录入');
    } catch {
      if (!silent) toast.error('草稿保存失败，请稍后重试');
    } finally {
      savingRef.current = false;
      setSavingDraft(false);
    }
  }, []);

  const restoreDraft = (draft: MeetingDraft) => {
    const d = draft.form_data ?? {};
    const fields = draft.custom_fields ?? [];
    const custom: Record<string, any> = {};
    fields.forEach((f) => { if (f.field_key in d) custom[f.field_key] = d[f.field_key]; });
    setValues({
      title: d.title ?? '', start: d.start ?? '', end: d.end ?? '', location: d.location ?? '',
      review_unit: d.review_unit ?? '', liaison: d.liaison ?? '', assigned_leader: d.assigned_leader ?? '',
      category_id: draft.category_id ?? null, supplement_reason: d.supplement_reason ?? '',
      leader_ids: d.leader_ids ?? [], member_ids: d.member_ids ?? [], member_dept_ids: d.member_dept_ids ?? [],
      custom,
    });
    setCustomFields(fields);
    setLastSavedAt(draft.updated_at ?? null);
    setNoFieldCategoryName('');
    toast.success('已恢复上次录入的草稿');
    if (fields.some((f) => f.field_type === 'file')) toast.error('文件附件无法随草稿保存，请重新选择文件');
    setDraftPrompt(null);
  };

  const checkDraft = useCallback(async (overrideEditId?: number | null) => {
    if (draftCheckedRef.current) return;
    draftCheckedRef.current = true;
    try {
      const draft: any = await draftApi.get();
      if (!draft) return;
      const ctx = draftContextRef.current;
      const currentEditId = overrideEditId !== undefined ? overrideEditId : ctx.editId;
      const samePage = draft.mode === ctx.mode && (ctx.mode !== 'edit' || draft.edit_id === currentEditId);
      if (!samePage) { toast.info('检测到其他页面的草稿，继续保存将覆盖它'); return; }
      setDraftPrompt(draft);
    } catch { /* 草稿读取失败不阻断录入 */ }
  }, []);

  useEffect(() => {
    categoryApi.tree().then(setCategories);
    departmentApi.tree().then(setDeptTree).catch(() => setDeptTree([]));
  }, []);

  const myDeptScope = useMemo(() => {
    const ids = user?.department_id ? subtreeDepartmentIds(deptTree, user.department_id) : [];
    return ids.length ? ids : (user?.department_id ? [user.department_id] : []);
  }, [deptTree, user?.department_id]);

  const memberDeptScope = useMemo(() => {
    if (!values.member_dept_ids?.length) return myDeptScope;
    const ids = [...new Set(values.member_dept_ids.flatMap((id) => subtreeDepartmentIds(deptTree, id)))];
    return ids.length ? ids : values.member_dept_ids;
  }, [values.member_dept_ids, deptTree, myDeptScope]);

  const loadFields = async (categoryId: number | null, silent = false) => {
    if (!categoryId) { setCustomFields([]); setNoFieldCategoryName(''); return; }
    try {
      const rows: any = await categoryApi.fields(categoryId);
      const active = Array.isArray(rows) ? rows.filter((f: CategoryField) => f.is_active !== false) : [];
      setCustomFields(active);
      if (active.length === 0) {
        const name = findCategoryName(categories, categoryId);
        setNoFieldCategoryName(name);
        if (!silent) toast.error(`会议类别「${name}」尚未配置基础信息字段，请在「会议类别 → 基础数据」中配置后再填写`);
      } else setNoFieldCategoryName('');
    } catch { setCustomFields([]); }
  };

  // 初始化 / 编辑回填
  useEffect(() => {
    let cancelled = false;
    setValues(emptyValues);
    setEditId(null);
    setProjectId(null);
    setCustomFields([]);
    setNoFieldCategoryName('');
    setFieldFiles({});
    setPendingFiles({});
    setErrors({});
    setLoading(false);
    setLastSavedAt(null);
    setSavingDraft(false);
    draftCheckedRef.current = false;

    if (mode === 'edit' && params.id) {
      const id = Number(params.id);
      setEditId(id);
      meetingApi.sign(id).catch(() => {});
      setLoading(true);
      meetingApi.get(id).then(async (data: any) => {
        if (cancelled) return;
        const project = data.project_info ?? {};
        setValues((v) => ({
          ...v,
          title: data.title ?? '',
          start: toLocalInput(data.meeting_time_start),
          end: toLocalInput(data.meeting_time_end),
          location: data.location ?? '',
          review_unit: data.review_unit ?? '',
          liaison: data.liaison ?? '',
          assigned_leader: data.assigned_leader ?? '',
          category_id: data.category_id ?? null,
          supplement_reason: data.supplement_reason ?? '',
          leader_ids: (data.personnel ?? []).filter((p: any) => p.role_type === 'leader').map((p: any) => p.user_id),
          member_ids: (data.personnel ?? []).filter((p: any) => p.role_type === 'member' && p.dept_assignment_id == null).map((p: any) => p.user_id),
          member_dept_ids: (data.dept_assignments ?? []).map((a: any) => a.department_id),
        }));
        setProjectId(project.id ?? null);
        const custom: Record<string, any> = {};
        const files: Record<string, any[]> = {};
        for (const f of (data.custom_fields ?? [])) {
          const raw = f.value;
          custom[f.field_key] = f.field_type === 'date' ? toDateInput(raw) : raw;
          if (f.field_type === 'file') {
            if (project.id) {
              const list: any = await attachmentApi.list('project_info', project.id, f.field_key).catch(() => null);
              if (cancelled) return;
              files[f.field_key] = list?.items ?? [];
            } else files[f.field_key] = [];
          }
        }
        if (cancelled) return;
        setValues((v) => ({ ...v, custom }));
        setCustomFields(data.custom_fields ?? []);
        setFieldFiles(files);
        if (!(data.custom_fields ?? []).length && data.category_id) {
          setNoFieldCategoryName(findCategoryName(categories, data.category_id));
        }
        void checkDraft(id);
      }).finally(() => { if (!cancelled) setLoading(false); });
    } else {
      void checkDraft();
    }
    return () => { cancelled = true; };
  }, [mode, params.id, checkDraft]);

  useEffect(() => {
    const timer = window.setInterval(() => { void saveDraft(true); }, AUTO_SAVE_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [saveDraft]);

  const handleCategoryChange = (value: number | null) => {
    set('category_id', value);
    setValues((v) => ({ ...v, custom: {} }));
    setPendingFiles({});
    setFieldFiles({});
    void loadFields(value);
  };

  const handleSubmit = async () => {
    const next: Record<string, string> = {};
    if (!values.title.trim()) next.title = '请输入会议名称';
    if (!values.start || !values.end) next.start = '请选择会议时间';
    if (!values.location.trim()) next.location = '请输入会议地点';
    if (!values.review_unit.trim()) next.review_unit = '请输入主审单位';
    if (values.category_id == null) next.category_id = '请选择会议类别';
    if (isSupplement && !values.supplement_reason.trim()) next.supplement_reason = '补录会议必须填写补交原因';
    for (const f of customFields) {
      if (f.required && f.field_type !== 'file' && (values.custom[f.field_key] == null || values.custom[f.field_key] === '')) {
        next[f.field_key] = `请填写${f.label}`;
      }
    }
    if (Object.keys(next).length) { setErrors(next); toast.error('请检查表单中标红的必填项'); return; }

    const missingFileField = customFields.find((field) => {
      if (field.field_type !== 'file' || !field.required) return false;
      const count = mode === 'edit' ? (fieldFiles[field.field_key]?.length ?? 0) : (pendingFiles[field.field_key]?.length ?? 0);
      return count === 0;
    });
    if (missingFileField) { toast.error(`请上传${missingFileField.label}`); return; }
    if (!values.member_ids.length && !values.member_dept_ids.length) {
      toast.error('请选择参会人，或选择参会部门由部门负责人后续指派'); return;
    }

    const customData: Record<string, unknown> = {};
    for (const field of customFields) {
      const raw = values.custom[field.field_key];
      if (field.field_type === 'file') customData[field.field_key] = projectId ? [] : (pendingFiles[field.field_key] ?? []).map((f) => f.name);
      else customData[field.field_key] = raw ?? null;
    }
    // datetime-local 值为 YYYY-MM-DDTHH:mm，补齐秒数以与后端 datetime 严格解析一致
    const toIso = (v: string) => (v.length === 16 ? `${v}:00` : v);
    const payload: Record<string, unknown> = {
      title: values.title.trim(),
      meeting_time_start: toIso(values.start),
      meeting_time_end: toIso(values.end),
      location: values.location.trim(),
      review_unit: values.review_unit.trim(),
      liaison: values.liaison,
      assigned_leader: values.assigned_leader,
      category_id: values.category_id,
      supplement_reason: values.supplement_reason || null,
      leader_ids: values.leader_ids,
      member_ids: values.member_ids,
      member_dept_ids: values.member_dept_ids,
      project_info: customFields.length ? { custom_data: customData } : null,
    };
    setSubmitting(true);
    try {
      let result: any;
      if (mode === 'create') result = await meetingApi.create(payload);
      else if (mode === 'supplement') result = await meetingApi.supplement(payload);
      else result = await meetingApi.update(editId!, payload);
      const detail = result?.id && customFields.some((f) => f.field_type === 'file')
        ? await meetingApi.get(result.id).catch(() => null) : null;
      const pid = detail?.project_info?.id;
      if (pid) {
        for (const field of customFields.filter((f) => f.field_type === 'file')) {
          for (const file of (pendingFiles[field.field_key] ?? [])) {
            await attachmentApi.upload(file, 'project_info', pid, field.field_key);
          }
        }
      }
      await draftApi.remove().catch(() => {});
      toast.success(mode === 'edit' ? '会议修改成功' : (isSupplement ? '会议补录成功' : '会议发起成功'));
      navigate('/');
    } finally {
      setSubmitting(false);
    }
  };

  const fieldControl = (field: CategoryField): ReactNode => {
    const val = values.custom[field.field_key] ?? '';
    if (field.field_type === 'textarea') {
      return <Textarea value={String(val)} onChange={(v) => setCustom(field.field_key, v)} rows={4} maxLength={2000} placeholder={field.placeholder || undefined} aria-label={field.label} />;
    }
    if (field.field_type === 'date') {
      return <DateTimePicker className="native-date-input" value={String(val)} onChange={(v) => setCustom(field.field_key, v)} ariaLabel={field.label} dateOnly />;
    }
    if (field.field_type === 'select') {
      return (
        <Select aria-label={field.label} placeholder={field.placeholder || '请选择'} selectedKey={val ? String(val) : null}
          onSelectionChange={(k) => setCustom(field.field_key, k == null ? '' : String(k))}>
          {(field.options ?? []).map((v) => <SelectItem key={v} id={v}>{v}</SelectItem>)}
        </Select>
      );
    }
    return <Input value={String(val)} onChange={(v) => setCustom(field.field_key, v)} maxLength={500} placeholder={field.placeholder || undefined} aria-label={field.label} />;
  };

  return (
    <div className="page-card" style={{ maxWidth: 1120, margin: '0 auto' }}>
      <div className="section-title">
        {title}
        <Chip color="blue" variant="caption" className="native-title-chip">每 5 分钟自动保存草稿</Chip>
      </div>
      <div style={{ marginBottom: 16 }}>
        <Button variant="secondary" leadingIcon={ArrowLeftOutlined as any} onClick={() => navigate(-1)}>返回</Button>
      </div>
      {loading && <div className="native-empty">加载中…</div>}

      <div className="native-card" style={{ marginBottom: 16 }}>
        <div className="native-card-title">会议信息</div>
        <div className="native-form-grid">
          <NativeFormField label="会议名称" required error={errors.title} className="native-field-full">
            <Input value={values.title} onChange={(v) => set('title', v)} placeholder="请输入会议名称" maxLength={200} aria-label="会议名称" />
          </NativeFormField>
          <NativeFormField label="会议时间" required error={errors.start} className="native-field-full">
            <div className="native-datetime-range">
              <DateTimePicker className="native-date-input" value={values.start} onChange={(v) => set('start', v)} ariaLabel="开始时间" placeholder="开始时间" />
              <span>至</span>
              <DateTimePicker className="native-date-input" value={values.end} onChange={(v) => set('end', v)} ariaLabel="结束时间" placeholder="结束时间" />
            </div>
          </NativeFormField>
          <NativeFormField label="会议地点" required error={errors.location}>
            <Input value={values.location} onChange={(v) => set('location', v)} placeholder="请输入会议地点" maxLength={200} aria-label="会议地点" />
          </NativeFormField>
          <NativeFormField label="主审人(发起)单位" required error={errors.review_unit}>
            <Input value={values.review_unit} onChange={(v) => set('review_unit', v)} placeholder="请输入主审人(发起)单位" maxLength={200} aria-label="主审单位" />
          </NativeFormField>
          <NativeFormField label="会议联络人">
            <Input value={values.liaison} onChange={(v) => set('liaison', v)} maxLength={50} aria-label="会议联络人" />
          </NativeFormField>
          <NativeFormField label="指派领导">
            <Input value={values.assigned_leader} onChange={(v) => set('assigned_leader', v)} maxLength={50} aria-label="指派领导" />
          </NativeFormField>
          <NativeFormField label="会议类别" required error={errors.category_id}>
            <DeptSelectLikeCategory
              categories={categories} value={values.category_id} onChange={handleCategoryChange}
            />
          </NativeFormField>
          {isSupplement && (
            <NativeFormField label="补交原因" required error={errors.supplement_reason} className="native-field-full">
              <Textarea value={values.supplement_reason} onChange={(v) => set('supplement_reason', v)} rows={2} placeholder="请说明补交原因" maxLength={500} aria-label="补交原因" />
            </NativeFormField>
          )}
        </div>
      </div>

      <div className="native-card" style={{ marginBottom: 16 }}>
        <div className="native-card-title">会议人员</div>
        <div className="native-form-grid" style={{ gridTemplateColumns: '1fr' }}>
          <NativeFormField label="参会负责人（本级及下级部门）" hint="仅显示本级及下级部门中具备「参会负责人」角色或管理员角色的人员；非必填">
            <UserSelect value={values.leader_ids} onChange={(v) => set('leader_ids', v)} onlyMeetingLeader scopeDeptIds={myDeptScope} placeholder="输入姓名搜索参会负责人" />
          </NativeFormField>
          <NativeFormField label="参会部门（本级及下级部门）" hint="参会人无法明确时，可先选择参会部门，由部门负责人后续指派具体人员；与参会人至少填一项">
            <DeptSelect value={values.member_dept_ids} onChange={(v) => set('member_dept_ids', v)} scopeDeptIds={myDeptScope} />
          </NativeFormField>
          <NativeFormField label="参会人（本级及下级部门）"
            hint={values.member_dept_ids.length
              ? '已选择参会部门，参会人仅可从所选部门及其下级部门中选择；也可留空由部门负责人后续指派'
              : '与参会部门至少填一项'}>
            <UserSelect value={values.member_ids} onChange={(v) => set('member_ids', v)} scopeDeptIds={memberDeptScope} />
          </NativeFormField>
        </div>
      </div>

      {values.category_id && customFields.length > 0 ? (
        <div className="native-card" style={{ marginBottom: 16 }}>
          <div className="native-card-title">基础信息（按类别自定义）</div>
          <div className="native-form-grid">
            {customFields.map((field) => {
              if (field.field_type === 'file') {
                return (
                  <NativeFormField key={field.field_key} label={field.label} required={field.required} className="native-field-full">
                    {mode === 'edit' && projectId ? (
                      <FileUpload relatedType="project_info" relatedId={projectId} fieldKey={field.field_key}
                        initialFiles={fieldFiles[field.field_key] ?? []} onChange={() => {}} />
                    ) : (
                      <div className="native-pending-files">
                        <input type="file" multiple style={{ display: 'none' }} aria-label={field.label}
                          onChange={(e) => {
                            const picked = Array.from(e.target.files ?? []);
                            setPendingFiles((p) => ({ ...p, [field.field_key]: [...(p[field.field_key] ?? []), ...picked] }));
                            e.target.value = '';
                          }} />
                        <Button variant="secondary" leadingIcon={UploadOutlined as any}
                          onClick={(e) => {
                            const input = (e.currentTarget.parentElement?.querySelector('input[type=file]') as HTMLInputElement);
                            input?.click();
                          }}>选择文件（保存会议后上传）</Button>
                        {(pendingFiles[field.field_key] ?? []).map((f, i) => (
                          <div className="file-list-item" key={`${f.name}-${i}`}>
                            <span>📎 {f.name}</span>
                            <Button size="xs" variant="ghost" leadingIcon={DeleteOutlined as any} aria-label="移除文件"
                              onClick={() => setPendingFiles((p) => ({ ...p, [field.field_key]: (p[field.field_key] ?? []).filter((_, idx) => idx !== i) }))} />
                          </div>
                        ))}
                      </div>
                    )}
                  </NativeFormField>
                );
              }
              return (
                <NativeFormField key={field.field_key} label={field.label} required={field.required} error={errors[field.field_key]}
                  className={field.field_type === 'textarea' ? 'native-field-full' : undefined}>
                  {fieldControl(field)}
                </NativeFormField>
              );
            })}
          </div>
        </div>
      ) : values.category_id && noFieldCategoryName ? (
        <div className="native-alert" style={{ marginBottom: 16 }}>
          会议类别「{noFieldCategoryName}」尚未配置基础信息字段，请先在「会议类别 → 基础数据」中为该类别配置字段。
        </div>
      ) : null}

      <div className="native-form-actions">
        <Button variant="secondary" onClick={() => navigate(-1)}>取消</Button>
        <Button variant="secondary" leadingIcon={SaveOutlined as any} onClick={() => void saveDraft(false)} disabled={savingDraft}>
          {savingDraft ? '保存中…' : '保存草稿'}
        </Button>
        <Button variant="primary" onClick={() => void handleSubmit()} disabled={submitting}>
          {submitting ? '提交中…' : '提交'}
        </Button>
        {lastSavedAt && (
          <span className="text-secondary"><ClockCircleOutlined /> 草稿保存于 {new Date(lastSavedAt).toLocaleTimeString('zh-CN')}</span>
        )}
      </div>

      {/* 草稿恢复确认 */}
      <AlertDialog
        isOpen={!!draftPrompt}
        onOpenChange={(v) => {
          if (!v) { void draftApi.remove().catch(() => {}); setLastSavedAt(null); setDraftPrompt(null); }
        }}
        title="发现未完成的会议草稿"
        description={draftPrompt ? `保存时间：${new Date(draftPrompt.updated_at).toLocaleString('zh-CN')}。是否恢复上次录入的内容？选择「放弃草稿」将删除该草稿。` : ''}
        confirmLabel="恢复草稿"
        cancelLabel="放弃草稿"
        variant="default"
        onConfirm={() => { if (draftPrompt) restoreDraft(draftPrompt); }}
      />
    </div>
  );
}

/** 会议类别树形单选（用原生 Select 平铺带缩进，保留层级可读） */
function DeptSelectLikeCategory({ categories, value, onChange }: {
  categories: TreeNode[]; value: number | null; onChange: (v: number | null) => void;
}) {
  const flatten = (nodes: TreeNode[], depth = 0): { id: string; label: string; depth: number }[] =>
    nodes.flatMap((n) => [{ id: String(n.id), label: `${'　'.repeat(depth)}${n.name}`, depth }, ...(n.children?.length ? flatten(n.children, depth + 1) : [])]);
  const options = flatten(categories);
  return (
    <Select aria-label="会议类别" placeholder="请选择会议类别" selectedKey={value == null ? null : String(value)}
      onSelectionChange={(k) => onChange(k == null ? null : Number(k))}>
      {options.map((o) => <SelectItem key={o.id} id={o.id}>{o.label}</SelectItem>)}
    </Select>
  );
}
