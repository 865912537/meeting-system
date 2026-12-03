import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Button } from '@/components/base/buttons/button';
import { Input } from '@/components/base/input/input';
import { Textarea } from '@/components/base/textarea/textarea';
import { Select, SelectItem } from '@/components/base/select/select';
import {
  Table, TableHeader, TableColumn, TableBody, TableRow, TableCell,
} from '@/components/base/table/table';
import { Modal, ModalHeader, ModalBody, ModalFooter, AlertDialog } from '@/components/base/modal/modal';
import { Chip } from '@/components/base/badges/chip';
import { toast } from '@/components/base/toast/toast';
import {
  ArrowLeftOutlined, PlusOutlined, EditOutlined, DeleteOutlined, LockOutlined,
  UnlockOutlined, CheckCircleOutlined, ClockCircleOutlined, PaperClipOutlined, SwapOutlined,
} from '@ant-design/icons';
import {
  feedbackApi, attachmentApi, type FeedbackDetail, type MemberOpinion, type LeaderOpinion, type DeptAssignment,
} from '@/api/opinions';
import { meetingApi } from '@/api/meetings';
import UserSelect from '@/components/UserSelect';
import UserTreeSelect from '@/components/UserTreeSelect';
import FileUpload from '@/components/FileUpload';
import DateTimePicker from '@/components/DateTimePicker';
import { OpinionStatusTag, ParticipantStatusTag, AssignmentStatusTag } from '@/components/StatusTags';
import { NativeFormField } from '@/components/native/NativeFormField';
import { departmentApi, type TreeNode } from '@/api/organization';
import { subtreeDepartmentIds } from '@/utils/department';
import { formatDateTime, formatFileSize } from '@/utils/format';
import { FEEDBACK_METHODS, FLOW_ACTION_LABEL, FLOW_STATUS_LABEL } from '@/utils/constants';
import { usePermission } from '@/hooks/usePermission';

type ModalKind = 'leader' | 'unit' | 'member' | 'attachments' | 'flow' | 'assign' | 'transfer' | 'leaderFlow' | 'leaderTransfer' | 'handover' | null;

interface OpinionForm {
  review_unit_ids: number[];
  reviewer_ids: number[];
  content: string;
  unit_name: string;
  contact_person: string;
  contact_info: string;
  feedback_method: string;
  feedback_at: string;
}
const emptyOpinion: OpinionForm = {
  review_unit_ids: [], reviewer_ids: [], content: '', unit_name: '', contact_person: '', contact_info: '',
  feedback_method: '', feedback_at: '',
};

export default function MeetingFeedbackPage() {
  const { id } = useParams();
  const meetingId = Number(id);
  const navigate = useNavigate();
  const { user, isMeetingLeader, canEditFeedback, canFlowFeedback } = usePermission();
  const [detail, setDetail] = useState<FeedbackDetail | null>(null);
  const [modalKind, setModalKind] = useState<ModalKind>(null);
  const [isSupplement, setIsSupplement] = useState(false);
  const [attachmentType, setAttachmentType] = useState<'leader' | 'member'>('member');
  const [editing, setEditing] = useState<any>(null);
  const [form, setForm] = useState<OpinionForm>(emptyOpinion);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [flowRecords, setFlowRecords] = useState<any[]>([]);
  const [returnTarget, setReturnTarget] = useState<MemberOpinion | null>(null);
  const [returnReason, setReturnReason] = useState('');
  const [assignTarget, setAssignTarget] = useState<DeptAssignment | null>(null);
  const [assignUserIds, setAssignUserIds] = useState<number[]>([]);
  const [transferTarget, setTransferTarget] = useState<MemberOpinion | null>(null);
  const [transferUserId, setTransferUserId] = useState<number | null>(null);
  const [transferReason, setTransferReason] = useState('');
  const [leaderTransferTarget, setLeaderTransferTarget] = useState<LeaderOpinion | null>(null);
  const [leaderTransferUserId, setLeaderTransferUserId] = useState<number | null>(null);
  const [leaderTransferReason, setLeaderTransferReason] = useState('');
  const [leaderFlowRecords, setLeaderFlowRecords] = useState<any[]>([]);
  const [handoverUserId, setHandoverUserId] = useState<number | null>(null);
  const [handoverReason, setHandoverReason] = useState('');
  const [deptTree, setDeptTree] = useState<TreeNode[]>([]);
  const [deleteTarget, setDeleteTarget] = useState<{ kind: 'leader' | 'unit' | 'member'; record: any } | null>(null);
  // 新建意见时暂存的附件（保存成功后统一上传）
  const [pendingFiles, setPendingFiles] = useState<File[]>([]);

  // 表单里选择的审查单位（单选，number[] 契约）
  const formReviewUnitIds = form.review_unit_ids;
  const reviewerScopeIds = useMemo(() => {
    if (!formReviewUnitIds?.length) return undefined;
    return formReviewUnitIds.flatMap((id) => subtreeDepartmentIds(deptTree, id));
  }, [formReviewUnitIds, deptTree]);
  const transferScopeIds = useMemo(() => {
    const deptId = (transferTarget as any)?.department_id;
    return deptId ? subtreeDepartmentIds(deptTree, deptId) : undefined;
  }, [transferTarget, deptTree]);
  const leaderTransferScopeIds = useMemo(() => {
    const deptId = leaderTransferTarget?.review_unit_id ?? user?.department_id;
    const ids = deptId ? subtreeDepartmentIds(deptTree, deptId) : [];
    return ids.length ? ids : (deptId ? [deptId] : undefined);
  }, [leaderTransferTarget, deptTree, user?.department_id]);
  const handoverScopeIds = useMemo(() => {
    const deptId = user?.department_id;
    const ids = deptId ? subtreeDepartmentIds(deptTree, deptId) : [];
    return ids.length ? ids : (deptId ? [deptId] : undefined);
  }, [deptTree, user?.department_id]);

  const load = useCallback(async () => {
    setDetail(await feedbackApi.detail(meetingId));
  }, [meetingId]);

  useEffect(() => {
    meetingApi.sign(meetingId).catch(() => {});
    void load();
  }, [load, meetingId]);
  useEffect(() => { departmentApi.tree(true).then(setDeptTree).catch(() => {}); }, []);

  const isFormOpen = ['leader', 'unit', 'member'].includes(modalKind ?? '');

  const set = <K extends keyof OpinionForm>(key: K, value: OpinionForm[K]) => {
    setForm((f) => ({ ...f, [key]: value }));
    setErrors((e) => ({ ...e, [key]: '' }));
  };

  // 本地时间 YYYY-MM-DDTHH:mm（datetime-local 需要的格式），避免 toISOString 的 UTC 偏差
  const nowLocalInput = () => {
    const d = new Date();
    const p = (n: number) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
  };

  const openForm = (kind: 'leader' | 'unit' | 'member', record?: any, supplement = false) => {
    setIsSupplement(supplement);
    setEditing(record ?? null);
    setErrors({});
    setPendingFiles([]);
    const defaultReviewUnit = user?.department_id ? [user.department_id] : [];
    const defaultReviewer = user?.id ? [user.id] : [];
    setForm(record ? {
      review_unit_ids: record.review_unit_id ? [record.review_unit_id] : defaultReviewUnit,
      reviewer_ids: record.reviewer_id ? [record.reviewer_id] : defaultReviewer,
      content: record.content ?? '',
      unit_name: record.unit_name ?? '',
      contact_person: record.contact_person ?? '',
      contact_info: record.contact_info ?? '',
      feedback_method: record.feedback_method ?? '',
      feedback_at: record.feedback_at ? String(record.feedback_at).slice(0, 16) : '',
    } : { ...emptyOpinion, review_unit_ids: defaultReviewUnit, reviewer_ids: defaultReviewer, feedback_at: nowLocalInput() });
    setModalKind(kind);
    if (kind === 'member' && record?.can_sign) {
      void feedbackApi.sign(record.id).then(() => load()).catch(() => {});
    }
  };

  const submitForm = async () => {
    const next: Record<string, string> = {};
    if (modalKind === 'unit') {
      if (!form.unit_name.trim()) next.unit_name = '请输入被反馈单位';
    } else {
      if (!form.review_unit_ids.length) next.review_unit_ids = '请选择审查单位';
      if (!form.content.trim()) next.content = '请输入审查意见';
    }
    if (Object.keys(next).length) { setErrors(next); return; }

    // datetime-local 是本地时间，补秒后原样提交，避免 toISOString 转成 UTC 造成 8 小时偏差
    const feedbackAt = form.feedback_at ? (form.feedback_at.length === 16 ? `${form.feedback_at}:00` : form.feedback_at) : undefined;
    const base: Record<string, unknown> = {
      review_unit_id: form.review_unit_ids[0] ?? null,
      reviewer_id: form.reviewer_ids[0] ?? null,
      feedback_at: feedbackAt,
    };
    const payload: Record<string, unknown> = modalKind === 'unit'
      ? {
        unit_name: form.unit_name.trim(),
        contact_person: form.contact_person,
        contact_info: form.contact_info,
        feedback_method: form.feedback_method || undefined,
        feedback_at: feedbackAt,
      }
      : {
        ...base,
        content: form.content,
        ...(modalKind === 'member' && !editing ? { is_supplement: isSupplement } : {}),
      };
    let saved: any = null;
    if (modalKind === 'leader') saved = editing ? await feedbackApi.updateLeader(editing.id, payload) : await feedbackApi.addLeader(meetingId, payload);
    else if (modalKind === 'unit') saved = editing ? await feedbackApi.updateUnit(editing.id, payload) : await feedbackApi.addUnit(meetingId, payload);
    else if (modalKind === 'member') saved = editing ? await feedbackApi.updateMember(editing.id, payload) : await feedbackApi.addMember(meetingId, payload);

    // 保存成功后，把新建时暂存的附件一次性传上去（relatedId 此时才拿到）
    const targetId = editing?.id ?? saved?.id;
    if (targetId && pendingFiles.length && (modalKind === 'leader' || modalKind === 'member')) {
      const relatedType = modalKind === 'leader' ? 'leader_opinion' : 'member_opinion';
      for (const file of pendingFiles) {
        try { await attachmentApi.upload(file, relatedType, targetId); } catch { /* 拦截器已提示 */ }
      }
      setPendingFiles([]);
    }

    await load();
    toast.success('保存成功');
    setModalKind(null);
  };

  const remove = (kind: 'leader' | 'unit' | 'member', record: any) => setDeleteTarget({ kind, record });

  const action = async (name: string, fn: () => Promise<unknown>) => {
    try { await fn(); toast.success(`${name}成功`); await load(); } catch { /* 拦截器已提示 */ }
  };

  const handleReturn = (record: MemberOpinion) => { setReturnTarget(record); setReturnReason(''); };
  const submitReturn = async () => {
    const reason = returnReason.trim();
    if (!reason) { toast.error('请填写退回原因'); return; }
    await feedbackApi.return(returnTarget!.id, reason);
    toast.success('意见已退回');
    setReturnTarget(null);
    void load();
  };

  const showFlow = async (record: MemberOpinion) => {
    setEditing(record);
    setFlowRecords(await feedbackApi.flowRecords(record.id));
    setModalKind('flow');
  };

  const openAssign = (record: DeptAssignment) => {
    setAssignTarget(record);
    setAssignUserIds([]);
    setModalKind('assign');
  };
  const submitAssign = async () => {
    if (!assignTarget) return;
    if (!assignUserIds.length) { toast.error('请至少选择一位参会人员'); return; }
    await feedbackApi.assignDept(meetingId, assignTarget.id, assignUserIds);
    toast.success('参会人员指派成功');
    setModalKind(null); setAssignTarget(null); setAssignUserIds([]);
    void load();
  };

  const openTransfer = (record: MemberOpinion) => {
    setTransferTarget(record); setTransferUserId(null); setTransferReason(''); setModalKind('transfer');
  };
  const submitTransfer = async () => {
    if (!transferTarget) return;
    if (!transferUserId) { toast.error('请选择接收人'); return; }
    await feedbackApi.transfer(transferTarget.id, transferUserId, transferReason || undefined);
    toast.success('意见已转交，接收人需重新签收');
    setModalKind(null); setTransferTarget(null); void load();
  };

  const openLeaderTransfer = (record: LeaderOpinion) => {
    setLeaderTransferTarget(record); setLeaderTransferUserId(null); setLeaderTransferReason(''); setModalKind('leaderTransfer');
  };
  const submitLeaderTransfer = async () => {
    if (!leaderTransferTarget) return;
    if (!leaderTransferUserId) { toast.error('请选择接收人'); return; }
    await feedbackApi.transferLeader(leaderTransferTarget.id, leaderTransferUserId, leaderTransferReason || undefined);
    toast.success('负责人意见已转交，接收人需重新签收');
    setModalKind(null); setLeaderTransferTarget(null); void load();
  };

  const showLeaderFlow = async (record: LeaderOpinion) => {
    setLeaderFlowRecords(await feedbackApi.leaderFlowRecords(record.id));
    setModalKind('leaderFlow');
  };

  const openHandover = () => { setHandoverUserId(null); setHandoverReason(''); setModalKind('handover'); };
  const submitHandover = async () => {
    if (!handoverUserId) { toast.error('请选择接收人'); return; }
    await meetingApi.transferLeader(meetingId, handoverUserId, handoverReason || undefined);
    toast.success('会议负责人已整体移交，接收人将负责填写意见并推进会议状态');
    setModalKind(null); setHandoverUserId(null); void load();
  };

  const meeting: any = detail?.meeting ?? {};
  const currentDeptName = user?.department?.name ?? '';
  const isMeetingCurrentLeader = !!user && meeting.current_leader_id === user.id;
  const hasAssignedDept = !!detail?.dept_assignments?.some(
    (a: DeptAssignment) => a.status === 'assigned' && (a.assigned_names?.length ?? 0) > 0,
  );

  const flowActionText = (v: string) => FLOW_ACTION_LABEL[v] ?? v ?? '-';
  const flowStatusText = (v: string) => (v ? (FLOW_STATUS_LABEL[v] ?? v) : '-');

  // 流转记录表
  const flowTable = (records: any[]) => (
    <div className="native-table-wrap">
      <Table aria-label="流转记录" size="sm">
        <TableHeader>
          <TableColumn isRowHeader>时间</TableColumn>
          <TableColumn>操作人</TableColumn>
          <TableColumn>操作</TableColumn>
          <TableColumn>状态变化</TableColumn>
          <TableColumn>备注</TableColumn>
        </TableHeader>
        <TableBody>
          {records.map((r, i) => (
            <TableRow key={r.id ?? i}>
              <TableCell>{formatDateTime(r.created_at)}</TableCell>
              <TableCell>{r.operator_name}</TableCell>
              <TableCell>{flowActionText(r.action)}</TableCell>
              <TableCell>{flowStatusText(r.from_status)} → {flowStatusText(r.to_status)}</TableCell>
              <TableCell>{r.remark || '-'}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {!records.length && <div className="native-empty">暂无流转记录</div>}
    </div>
  );

  return (
    <div className="page-card">
      <div className="section-title">会议反馈 — {meeting.title ?? ''}</div>
      <div style={{ marginBottom: 16 }}>
        <Button variant="secondary" leadingIcon={ArrowLeftOutlined as any} onClick={() => navigate('/')}>返回</Button>
      </div>

      {detail && (
        <>
          {/* 参会负责人意见 */}
          <div className="native-card native-feedback-section">
            <div className="native-section-header">
              <span className="native-card-title">参会负责人意见</span>
              {isMeetingLeader && canEditFeedback && (
                <Button size="small" variant="primary" leadingIcon={PlusOutlined as any} onClick={() => openForm('leader')}>添加</Button>
              )}
            </div>
            <div className="native-table-wrap">
              <Table aria-label="参会负责人意见" size="sm" className="native-opinion-table">
                <TableHeader>
                  <TableColumn isRowHeader>审查单位</TableColumn>
                  <TableColumn>审查意见</TableColumn>
                  <TableColumn>反馈时间</TableColumn>
                  <TableColumn>审查人</TableColumn>
                  <TableColumn>流转状态</TableColumn>
                  <TableColumn>附件</TableColumn>
                  <TableColumn>操作</TableColumn>
                </TableHeader>
                <TableBody>
                  {(detail.leader_opinions ?? []).map((r) => (
                    <TableRow key={r.id}>
                      <TableCell>{r.review_unit}</TableCell>
                      <TableCell>{r.content}</TableCell>
                      <TableCell>{formatDateTime(r.feedback_at)}</TableCell>
                      <TableCell>{r.reviewer_name || r.reviewer || '-'}</TableCell>
                      <TableCell><ParticipantStatusTag status={r.participant_status || 'signed'} /></TableCell>
                      <TableCell>
                        <Button size="xs" variant="ghost" leadingIcon={PaperClipOutlined as any}
                          onClick={() => { setEditing(r); setAttachmentType('leader'); setModalKind('attachments'); }}>
                          {r.attachments?.length ?? 0} 个
                        </Button>
                      </TableCell>
                      <TableCell>
                        <span className="native-row-actions">
                          {r.can_sign && canFlowFeedback && (
                            <Button size="xs" variant="ghost" leadingIcon={CheckCircleOutlined as any} onClick={() => void action('签收', () => feedbackApi.signLeader(r.id))}>签收</Button>
                          )}
                          {r.can_submit_feedback && canFlowFeedback && (
                            <Button size="xs" variant="ghost" leadingIcon={CheckCircleOutlined as any} onClick={() => void action('提交反馈', () => feedbackApi.submitLeaderFeedback(r.id))}>提交反馈</Button>
                          )}
                          {r.can_edit && <Button size="xs" variant="ghost" leadingIcon={EditOutlined as any} aria-label="编辑" onClick={() => openForm('leader', r)} />}
                          {r.can_delete && <Button size="xs" variant="ghost" leadingIcon={DeleteOutlined as any} aria-label="删除" onClick={() => remove('leader', r)} />}
                          <Button size="xs" variant="ghost" onClick={() => void showLeaderFlow(r)}>查看流转过程</Button>
                        </span>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              {!detail.leader_opinions?.length && <div className="native-empty">暂无参会负责人意见</div>}
            </div>
          </div>

          {/* 被反馈单位信息 */}
          <div className="native-card native-feedback-section">
            <div className="native-section-header">
              <span className="native-card-title">被反馈单位信息</span>
              {(canEditFeedback || canFlowFeedback) && (
                <Button size="small" variant="primary" leadingIcon={PlusOutlined as any} onClick={() => openForm('unit')}>添加</Button>
              )}
            </div>
            <div className="native-table-wrap">
              <Table aria-label="被反馈单位信息" size="sm">
                <TableHeader>
                  <TableColumn isRowHeader>被反馈单位</TableColumn>
                  <TableColumn>被反馈人</TableColumn>
                  <TableColumn>联系方式</TableColumn>
                  <TableColumn>反馈时间</TableColumn>
                  <TableColumn>反馈方式</TableColumn>
                  <TableColumn>操作</TableColumn>
                </TableHeader>
                <TableBody>
                  {(detail.feedback_units ?? []).map((r: any, i) => (
                    <TableRow key={r.id ?? i}>
                      <TableCell>{r.unit_name}</TableCell>
                      <TableCell>{r.contact_person}</TableCell>
                      <TableCell>{r.contact_info}</TableCell>
                      <TableCell>{formatDateTime(r.feedback_at)}</TableCell>
                      <TableCell>{r.feedback_method}</TableCell>
                      <TableCell>
                        {isMeetingLeader ? (
                          <span className="native-row-actions">
                            <Button size="xs" variant="ghost" leadingIcon={EditOutlined as any} aria-label="编辑" onClick={() => openForm('unit', r)} />
                            <Button size="xs" variant="ghost" leadingIcon={DeleteOutlined as any} aria-label="删除" onClick={() => remove('unit', r)} />
                          </span>
                        ) : <span className="text-secondary">仅参会负责人可修改/删除</span>}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              {!detail.feedback_units?.length && <div className="native-empty">暂无被反馈单位信息</div>}
            </div>
          </div>

          {/* 参会部门指派 */}
          {!!detail.dept_assignments?.length && (
            <div className="native-card native-feedback-section">
              <div className="native-section-header"><span className="native-card-title">参会部门指派</span></div>
              <div className="native-table-wrap">
                <Table aria-label="参会部门指派" size="sm">
                  <TableHeader>
                    <TableColumn isRowHeader>参会部门</TableColumn>
                    <TableColumn>状态</TableColumn>
                    <TableColumn>指派人</TableColumn>
                    <TableColumn>参会人员</TableColumn>
                    <TableColumn>操作</TableColumn>
                  </TableHeader>
                  <TableBody>
                    {detail.dept_assignments.map((r) => (
                      <TableRow key={r.id}>
                        <TableCell>{r.department_name}</TableCell>
                        <TableCell><AssignmentStatusTag status={r.status} /></TableCell>
                        <TableCell>{r.assigner_name || '-'}</TableCell>
                        <TableCell>{r.assigned_names?.length ? r.assigned_names.join('、') : '-'}</TableCell>
                        <TableCell>
                          {r.can_assign && canFlowFeedback ? (
                            <Button size="xs" variant="ghost" onClick={() => void openAssign(r)}>
                              {r.status === 'pending' ? '指派' : '重新指派'}
                            </Button>
                          ) : <span className="text-secondary">仅本部门负责人可指派</span>}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </div>
          )}

          {/* 参会人审查意见 */}
          {hasAssignedDept && (
            <div className="native-card native-feedback-section">
              <div className="native-section-header">
                <span className="native-card-title">参会人审查意见</span>
                <span className="native-row-actions">
                  {(canFlowFeedback || canEditFeedback) && detail?.member_opinions?.some(
                    (o: MemberOpinion) => o.participant_status === 'feedbacked' || o.status === 'received',
                  ) && (
                    <Button size="small" variant="secondary" leadingIcon={PlusOutlined as any} onClick={() => openForm('member', undefined, true)}>补充意见</Button>
                  )}
                  {canEditFeedback && (
                    <Button size="small" variant="primary" leadingIcon={PlusOutlined as any} onClick={() => openForm('member')}>添加</Button>
                  )}
                </span>
              </div>
              <div className="native-table-wrap">
                <Table aria-label="参会人审查意见" size="sm" className="native-opinion-table">
                  <TableHeader>
                    <TableColumn isRowHeader>审查单位</TableColumn>
                    <TableColumn>审查意见</TableColumn>
                    <TableColumn>审查人</TableColumn>
                    <TableColumn>填写人</TableColumn>
                    <TableColumn>附件</TableColumn>
                    <TableColumn>意见状态</TableColumn>
                    <TableColumn>参会人状态</TableColumn>
                    <TableColumn>操作</TableColumn>
                  </TableHeader>
                  <TableBody>
                    {(detail.member_opinions ?? []).map((r) => (
                      <TableRow key={r.id}>
                        <TableCell>
                          <span className="native-cell-stack">
                            {r.review_unit}
                            {r.is_supplement && <Chip color="blue" variant="caption">补充</Chip>}
                          </span>
                        </TableCell>
                        <TableCell>{r.content}</TableCell>
                        <TableCell>{r.reviewer_name || r.reviewer || '-'}</TableCell>
                        <TableCell>{r.creator_name || '-'}</TableCell>
                        <TableCell>
                          <Button size="xs" variant="ghost" leadingIcon={PaperClipOutlined as any}
                            onClick={() => { setEditing(r); setAttachmentType('member'); setModalKind('attachments'); }}>
                            {r.attachments?.length ?? 0} 个
                          </Button>
                        </TableCell>
                        <TableCell><OpinionStatusTag status={r.status} /></TableCell>
                        <TableCell><ParticipantStatusTag status={r.participant_status} /></TableCell>
                        <TableCell>
                          <span className="native-row-actions">
                            {r.can_edit && <Button size="xs" variant="ghost" leadingIcon={EditOutlined as any} aria-label="填写/编辑意见" onClick={() => openForm('member', r)} />}
                            {r.can_delete && <Button size="xs" variant="ghost" leadingIcon={DeleteOutlined as any} aria-label="删除" onClick={() => remove('member', r)} />}
                            {r.can_start_feedback && canFlowFeedback && <Button size="xs" variant="ghost" leadingIcon={ClockCircleOutlined as any} aria-label="开始反馈" onClick={() => void action('开始反馈', () => feedbackApi.startFeedback(r.id))} />}
                            {r.can_submit_feedback && canFlowFeedback && <Button size="xs" variant="ghost" leadingIcon={CheckCircleOutlined as any} onClick={() => void action('提交反馈', () => feedbackApi.submitFeedback(r.id))}>提交</Button>}
                            {r.can_return && canFlowFeedback && <Button size="xs" variant="ghost" onClick={() => handleReturn(r)}>退回</Button>}
                            {r.can_lock && canFlowFeedback && <Button size="xs" variant="ghost" leadingIcon={LockOutlined as any} aria-label="锁定" onClick={() => { void action('锁定', () => feedbackApi.lock(r.id)); }} />}
                            {r.can_unlock && canFlowFeedback && <Button size="xs" variant="ghost" leadingIcon={UnlockOutlined as any} aria-label="解锁" onClick={() => void action('解锁', () => feedbackApi.unlock(r.id))} />}
                            <Button size="xs" variant="ghost" onClick={() => void showFlow(r)}>查看流转过程</Button>
                          </span>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
                {!detail.member_opinions?.length && <div className="native-empty">暂无参会人审查意见</div>}
              </div>
            </div>
          )}

          {/* 基础信息 */}
          <div className="native-card native-feedback-section">
            <div className="native-card-title">基础信息</div>
            {detail.custom_fields?.length ? (
              <div className="native-desc-grid">
                {(detail.custom_fields ?? []).map((f: any) => (
                  <div className={`native-desc-item ${f.field_type === 'textarea' || f.field_type === 'file' ? 'is-full' : ''}`} key={f.field_key}>
                    <span className="native-desc-label">{f.label}</span>
                    <span className="native-desc-value">
                      {f.field_type === 'file'
                        ? ((detail.field_files?.[f.field_key] ?? []).length
                          ? (detail.field_files[f.field_key] ?? []).map((a: any) => (
                            <div key={a.id}>
                              <a href="#" onClick={(e) => { e.preventDefault(); attachmentApi.download(a.id, a.file_name); }}>📎 {a.file_name}</a>
                              <span className="text-secondary">({formatFileSize(a.file_size)})</span>
                            </div>
                          )) : '-')
                        : (f.value || '-')}
                    </span>
                  </div>
                ))}
              </div>
            ) : <div className="text-secondary" style={{ padding: '12px 0' }}>该类别未配置基础数据字段</div>}
          </div>
        </>
      )}

      {/* 指派参会人员 */}
      <Modal isOpen={modalKind === 'assign'} onOpenChange={(v) => { if (!v) setModalKind(null); }} size="lg"
        className="assign-tree-modal" aria-label="指派参会人员">
        <ModalHeader title={`指派参会人员 — ${assignTarget?.department_name ?? ''}`}
          description="从部门/人员树中勾选：勾选部门会指派该部门及下级全部人员，勾选人员则单独指派；范围为当前部门及下级，指派后自动生成参会人意见。" />
        <ModalBody>
          <div className="native-field">
            <label className="native-field-label">指派对象</label>
            <UserTreeSelect value={assignUserIds} onChange={setAssignUserIds}
              scopeDeptIds={handoverScopeIds} placeholder="展开部门树选择人员或部门" />
          </div>
        </ModalBody>
        <ModalFooter>
          <Button variant="secondary" onClick={() => setModalKind(null)}>取消</Button>
          <Button variant="primary" onClick={() => void submitAssign()}>确认指派</Button>
        </ModalFooter>
      </Modal>

      {/* 转交参会人意见 */}
      <Modal isOpen={modalKind === 'transfer'} onOpenChange={(v) => { if (!v) setModalKind(null); }} size="md" aria-label="转交意见">
        <ModalHeader title={`转交意见 — ${transferTarget?.reviewer_name || transferTarget?.reviewer || ''}`}
          description="转交后由接收人重新签收并反馈，原处理人不再操作；仅可转给本级或下级部门人员。" />
        <ModalBody>
          <div className="native-form-grid" style={{ gridTemplateColumns: '1fr' }}>
            <NativeFormField label="接收人">
              <UserSelect value={transferUserId === null ? [] : [transferUserId]} onChange={(v) => setTransferUserId(v[0] ?? null)}
                departmentIds={transferScopeIds} placeholder="输入姓名搜索接收人（本级或下级部门）" />
            </NativeFormField>
            <NativeFormField label="转交说明（可选）">
              <Textarea value={transferReason} onChange={(v) => setTransferReason(v)} rows={3} placeholder="填写转交原因，便于流转追溯" aria-label="转交说明" />
            </NativeFormField>
          </div>
        </ModalBody>
        <ModalFooter>
          <Button variant="secondary" onClick={() => setModalKind(null)}>取消</Button>
          <Button variant="primary" onClick={() => void submitTransfer()}>确认转交</Button>
        </ModalFooter>
      </Modal>

      {/* 转交负责人意见 */}
      <Modal isOpen={modalKind === 'leaderTransfer'} onOpenChange={(v) => { if (!v) setModalKind(null); }} size="md" aria-label="转交负责人意见">
        <ModalHeader title={`转交负责人意见 — ${leaderTransferTarget?.reviewer_name || leaderTransferTarget?.reviewer || ''}`}
          description="仅可转交给本级或下级部门中具备「参会负责人」角色的用户；转交后接收人需重新签收并继续反馈。" />
        <ModalBody>
          <div className="native-form-grid" style={{ gridTemplateColumns: '1fr' }}>
            <NativeFormField label="接收人">
              <UserSelect value={leaderTransferUserId === null ? [] : [leaderTransferUserId]} onChange={(v) => setLeaderTransferUserId(v[0] ?? null)}
                departmentIds={leaderTransferScopeIds} onlyMeetingLeader placeholder="输入姓名搜索参会负责人（本级或下级部门）" />
            </NativeFormField>
            <NativeFormField label="转交说明（可选）">
              <Textarea value={leaderTransferReason} onChange={(v) => setLeaderTransferReason(v)} rows={3} placeholder="填写转交原因，便于流转追溯" aria-label="转交说明" />
            </NativeFormField>
          </div>
        </ModalBody>
        <ModalFooter>
          <Button variant="secondary" onClick={() => setModalKind(null)}>取消</Button>
          <Button variant="primary" onClick={() => void submitLeaderTransfer()}>确认转交</Button>
        </ModalFooter>
      </Modal>

      {/* 会议负责人整体移交 */}
      <Modal isOpen={modalKind === 'handover'} onOpenChange={(v) => { if (!v) setModalKind(null); }} size="md" aria-label="移交会议负责人">
        <ModalHeader title="移交会议负责人"
          description="移交后，接收人将全面接替你负责本次会议：从参会负责人名单中移除你、加入接收人；你可填写的负责人意见将清空并转交接收人；会议状态的推进/回退权限同时转移。" />
        <ModalBody>
          <div className="native-form-grid" style={{ gridTemplateColumns: '1fr' }}>
            <NativeFormField label="接收人">
              <UserSelect value={handoverUserId === null ? [] : [handoverUserId]} onChange={(v) => setHandoverUserId(v[0] ?? null)}
                departmentIds={handoverScopeIds} onlyMeetingLeader single placeholder="输入姓名搜索参会负责人（本级或下级部门）" />
            </NativeFormField>
            <NativeFormField label="移交说明（可选）">
              <Textarea value={handoverReason} onChange={(v) => setHandoverReason(v)} rows={3} placeholder="填写移交原因，便于流转追溯" aria-label="移交说明" />
            </NativeFormField>
          </div>
        </ModalBody>
        <ModalFooter>
          <Button variant="secondary" onClick={() => setModalKind(null)}>取消</Button>
          <Button variant="primary" onClick={() => void submitHandover()}>确认移交</Button>
        </ModalFooter>
      </Modal>

      {/* 意见表单弹窗（负责人 / 被反馈单位 / 参会人） */}
      <Modal isOpen={isFormOpen} onOpenChange={(v) => { if (!v) setModalKind(null); }} size="lg"
        aria-label={modalKind === 'leader' ? '参会负责人意见' : modalKind === 'unit' ? '被反馈单位信息' : '参会人审查意见'}>
        <ModalHeader title={`${editing ? '编辑' : (isSupplement && modalKind === 'member' ? '补充' : '添加')}${modalKind === 'leader' ? '参会负责人意见' : modalKind === 'unit' ? '被反馈单位信息' : '参会人审查意见'}`} />
        <ModalBody>
          <div className="native-form-grid">
            {modalKind === 'leader' && (
              <>
                <NativeFormField label="审查单位" required error={errors.review_unit_ids} hint="系统默认当前用户所在部门，不可修改">
                  <div className="native-readonly-field">{form.review_unit_ids.length
                    ? (deptTree.find((d) => d.id === form.review_unit_ids[0])?.name ?? currentDeptName ?? '当前部门')
                    : (currentDeptName ?? '当前部门')}</div>
                </NativeFormField>
                <NativeFormField label="审查意见" required error={errors.content} className="native-field-full">
                  <Textarea value={form.content} onChange={(v) => set('content', v)} rows={4} aria-label="审查意见" />
                </NativeFormField>
                <NativeFormField label="审查人" hint={reviewerScopeIds ? '仅可从所选审查单位及其下级部门中选择' : '请先选择审查单位以限定人员范围'}>
                  <UserSelect single value={form.reviewer_ids} onChange={(v) => set('reviewer_ids', v)} departmentIds={reviewerScopeIds} placeholder="输入姓名搜索审查人" />
                </NativeFormField>
                <NativeFormField label="反馈时间">
                  <DateTimePicker className="native-date-input" value={form.feedback_at} onChange={(v) => set('feedback_at', v)} ariaLabel="反馈时间" />
                </NativeFormField>
              </>
            )}
            {modalKind === 'unit' && (
              <>
                <NativeFormField label="被反馈单位" required error={errors.unit_name}>
                  <Input value={form.unit_name} onChange={(v) => set('unit_name', v)} aria-label="被反馈单位" />
                </NativeFormField>
                <NativeFormField label="被反馈人">
                  <Input value={form.contact_person} onChange={(v) => set('contact_person', v)} aria-label="被反馈人" />
                </NativeFormField>
                <NativeFormField label="联系方式">
                  <Input value={form.contact_info} onChange={(v) => set('contact_info', v)} aria-label="联系方式" />
                </NativeFormField>
                <NativeFormField label="反馈时间">
                  <DateTimePicker className="native-date-input" value={form.feedback_at} onChange={(v) => set('feedback_at', v)} ariaLabel="反馈时间" />
                </NativeFormField>
                <NativeFormField label="反馈方式">
                  <Select aria-label="反馈方式" placeholder="请选择" selectedKey={form.feedback_method || null}
                    onSelectionChange={(k) => set('feedback_method', k == null ? '' : String(k))}>
                    {FEEDBACK_METHODS.map((v) => <SelectItem key={v} id={v}>{v}</SelectItem>)}
                  </Select>
                </NativeFormField>
              </>
            )}
            {modalKind === 'member' && (
              <>
                <NativeFormField label="审查单位" required error={errors.review_unit_ids} hint="系统默认当前用户所在部门，不可修改">
                  <div className="native-readonly-field">{form.review_unit_ids.length
                    ? (deptTree.find((d) => d.id === form.review_unit_ids[0])?.name ?? currentDeptName ?? '当前部门')
                    : (currentDeptName ?? '当前部门')}</div>
                </NativeFormField>
                <NativeFormField label="审查意见" required error={errors.content} className="native-field-full">
                  <Textarea value={form.content} onChange={(v) => set('content', v)} rows={4} aria-label="审查意见" />
                </NativeFormField>
                <NativeFormField label="审查人" hint="系统默认当前用户，不可修改">
                  <UserSelect single disabled value={form.reviewer_ids} onChange={(v) => set('reviewer_ids', v)} departmentIds={reviewerScopeIds} placeholder="输入姓名搜索审查人" />
                </NativeFormField>
                <div className="text-secondary" style={{ fontSize: 12 }}>意见创建人将自动记录为当前填写人</div>
              </>
            )}
            {(modalKind === 'leader' || modalKind === 'member') && (
              <div className="native-field-full native-upload-block">
                <div className="native-field-label">附件</div>
                <FileUpload
                  relatedType={modalKind === 'leader' ? 'leader_opinion' : 'member_opinion'}
                  relatedId={editing?.id ?? null}
                  disabled={editing ? !editing?.can_edit : false}
                  initialFiles={editing?.attachments ?? []}
                  onChange={() => void load()}
                  pendingFiles={pendingFiles}
                  onPendingFilesChange={setPendingFiles}
                />
                {!editing && <div className="text-secondary" style={{ fontSize: 12, marginTop: 6 }}>可先选好附件，点「保存」后随意见一并上传。</div>}
              </div>
            )}
          </div>
        </ModalBody>
        <ModalFooter>
          <Button variant="secondary" onClick={() => setModalKind(null)}>取消</Button>
          <Button variant="primary" onClick={() => void submitForm()}>保存</Button>
        </ModalFooter>
      </Modal>

      {/* 附件管理 */}
      <Modal isOpen={modalKind === 'attachments'} onOpenChange={(v) => { if (!v) setModalKind(null); }} size="md"
        aria-label={`附件管理 — ${attachmentType === 'leader' ? '参会负责人意见' : '参会人审查意见'}`}>
        <ModalHeader title={`附件管理 — ${attachmentType === 'leader' ? '参会负责人意见' : '参会人审查意见'}`} />
        <ModalBody>
          {editing && (
            <>
              <FileUpload relatedType={attachmentType === 'leader' ? 'leader_opinion' : 'member_opinion'}
                relatedId={editing.id} disabled={!editing.can_edit} initialFiles={editing.attachments ?? []} onChange={() => void load()} />
              {attachmentType === 'member' && editing.status === 'locked' && (
                <div className="text-secondary" style={{ marginTop: 8, fontSize: 12 }}>该审查意见已被上级锁定，附件不可增删。</div>
              )}
              {attachmentType === 'leader' && !isMeetingLeader && (
                <div className="text-secondary" style={{ marginTop: 8, fontSize: 12 }}>仅参会负责人可上传/删除负责人意见附件。</div>
              )}
            </>
          )}
        </ModalBody>
      </Modal>

      {/* 流转记录 */}
      <Modal isOpen={modalKind === 'flow'} onOpenChange={(v) => { if (!v) setModalKind(null); }} size="lg" aria-label="意见流转记录">
        <ModalHeader title="意见流转记录" />
        <ModalBody>{flowTable(flowRecords)}</ModalBody>
      </Modal>
      <Modal isOpen={modalKind === 'leaderFlow'} onOpenChange={(v) => { if (!v) setModalKind(null); }} size="lg" aria-label="负责人意见流转记录">
        <ModalHeader title="负责人意见流转记录" />
        <ModalBody>{flowTable(leaderFlowRecords)}</ModalBody>
      </Modal>

      {/* 退回意见 */}
      <Modal isOpen={!!returnTarget} onOpenChange={(v) => { if (!v) setReturnTarget(null); }} size="md" aria-label="退回审查意见">
        <ModalHeader title="退回审查意见" description="退回后该意见可重新编辑并提交。" />
        <ModalBody>
          <NativeFormField label="退回原因" required>
            <Textarea value={returnReason} onChange={(v) => setReturnReason(v)} rows={3} placeholder="请输入退回原因" maxLength={500} aria-label="退回原因" />
          </NativeFormField>
        </ModalBody>
        <ModalFooter>
          <Button variant="secondary" onClick={() => setReturnTarget(null)}>取消</Button>
          <Button variant="primary" onClick={() => void submitReturn()}>确认退回</Button>
        </ModalFooter>
      </Modal>

      {/* 删除确认 */}
      <AlertDialog
        isOpen={!!deleteTarget}
        onOpenChange={(v) => { if (!v) setDeleteTarget(null); }}
        title="确认删除"
        description="删除后不可恢复，确定继续吗？"
        confirmLabel="删除"
        cancelLabel="取消"
        onConfirm={async () => {
          if (!deleteTarget) return;
          const { kind, record } = deleteTarget;
          if (kind === 'leader') await feedbackApi.removeLeader(record.id);
          if (kind === 'unit') await feedbackApi.removeUnit(record.id);
          if (kind === 'member') await feedbackApi.removeMember(record.id);
          toast.success('删除成功');
          setDeleteTarget(null);
          void load();
        }}
      />
    </div>
  );
}
