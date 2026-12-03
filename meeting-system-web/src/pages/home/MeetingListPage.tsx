import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Button } from '@/components/base/buttons/button';
import { Input } from '@/components/base/input/input';
import { Select, SelectItem } from '@/components/base/select/select';
import { Modal, ModalHeader, ModalBody, ModalFooter, AlertDialog } from '@/components/base/modal/modal';
import { Drawer, DrawerBody, DrawerFooter, DrawerHeader } from '@/components/base/drawer/drawer';
import { Chip } from '@/components/base/badges/chip';
import { toast } from '@/components/base/toast/toast';
import {
  PlusOutlined, CopyOutlined, EyeOutlined, EditOutlined, MessageOutlined,
  SwapOutlined, CheckCircleOutlined, ClockCircleOutlined, DeleteOutlined,
} from '@ant-design/icons';
import { meetingApi, type MeetingItem } from '@/api/meetings';
import { categoryApi, departmentApi, type TreeNode } from '@/api/organization';
import MeetingDetailModal from '@/components/MeetingDetailModal';
import DateTimePicker from '@/components/DateTimePicker';
import UserSelect from '@/components/UserSelect';
import { MeetingStatusTag } from '@/components/StatusTags';
import { usePermission } from '@/hooks/usePermission';
import { formatDateTime, formatParticipants } from '@/utils/format';
import { subtreeDepartmentIds } from '@/utils/department';
import { MEETING_STATUS, MEETING_STATUS_FLOW } from '@/utils/constants';

type ListFilters = { category?: number; status?: string; dates?: [string, string]; keyword?: string };

const STATUS_FLOW_DESC: Record<string, string> = {
  pending: '会议已创建，等待召开',
  ongoing: '会议正在召开中',
  pending_review: '会议结束，意见待流转与反馈',
  feedback_completed: '各方反馈已完成，等待归档',
  completed: '流程闭环，状态不可再修改',
};

export default function MeetingListPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [items, setItems] = useState<MeetingItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(() => Number(searchParams.get('page')) || 1);
  const [pageSize] = useState(() => Number(searchParams.get('page_size')) || 12);
  const [categories, setCategories] = useState<TreeNode[]>([]);
  const [filters, setFilters] = useState<ListFilters>(() => {
    const start = searchParams.get('start');
    const end = searchParams.get('end');
    const category = searchParams.get('category');
    return {
      category: category ? Number(category) : undefined,
      status: searchParams.get('status') || undefined,
      dates: start && end ? [start, end] : undefined,
      keyword: searchParams.get('keyword') || undefined,
    };
  });
  const [keywordText, setKeywordText] = useState(filters.keyword ?? '');
  const [detailId, setDetailId] = useState<number | null>(null);
  const [deptTree, setDeptTree] = useState<TreeNode[]>([]);
  const [handoverRow, setHandoverRow] = useState<MeetingItem | null>(null);
  const [handoverUserId, setHandoverUserId] = useState<number | null>(null);
  const [handoverReason, setHandoverReason] = useState('');
  const [deleteTarget, setDeleteTarget] = useState<MeetingItem | null>(null);
  const [signatureRow, setSignatureRow] = useState<MeetingItem | null>(null);
  const [flowRow, setFlowRow] = useState<MeetingItem | null>(null);
  const navigate = useNavigate();
  const { user, canCreateMeeting, canEditMeetings, isSystemAdmin, hasPermission } = usePermission();

  const syncUrl = useCallback((f: ListFilters, p: number, size: number) => {
    const params = new URLSearchParams();
    if (f.category) params.set('category', String(f.category));
    if (f.status) params.set('status', f.status);
    if (f.dates?.[0]) params.set('start', f.dates[0]);
    if (f.dates?.[1]) params.set('end', f.dates[1]);
    if (f.keyword) params.set('keyword', f.keyword);
    if (p !== 1) params.set('page', String(p));
    if (size !== 12) params.set('page_size', String(size));
    setSearchParams(params, { replace: true });
  }, [setSearchParams]);

  const applyFilters = (patch: Partial<ListFilters>) => {
    const next = { ...filters, ...patch };
    setFilters(next);
    setPage(1);
    syncUrl(next, 1, pageSize);
  };

  const changePage = (p: number) => { setPage(p); syncUrl(filters, p, pageSize); };

  const load = useCallback(async () => {
    const result = await meetingApi.list({
      page, page_size: pageSize,
      category_id: filters.category,
      status: filters.status,
      start_date: filters.dates?.[0],
      end_date: filters.dates?.[1],
      keyword: filters.keyword,
    });
    setItems(result.items);
    setTotal(result.total);
  }, [page, pageSize, filters]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => { categoryApi.tree().then(setCategories); }, []);
  useEffect(() => { departmentApi.tree().then(setDeptTree).catch(() => {}); }, []);

  const handoverScopeIds = useMemo(() => {
    const deptId = user?.department_id;
    const ids = deptId ? subtreeDepartmentIds(deptTree, deptId) : [];
    return ids.length ? ids : (deptId ? [deptId] : undefined);
  }, [deptTree, user?.department_id]);

  const categoryOptions = (nodes: TreeNode[]): { id: string; label: string }[] =>
    nodes.flatMap((n) => [{ id: String(n.id), label: n.name }, ...(n.children?.length ? categoryOptions(n.children) : [])]);

  const changeStatus = async (row: MeetingItem, target: string) => {
    await meetingApi.updateStatus(row.id, target);
    toast.success(`状态已更新为「${MEETING_STATUS[target]?.text ?? target}」`);
    load();
  };

  const statusButtons = (row: MeetingItem) => {
    const leaderId = row.current_leader?.id ?? row.creator?.id;
    if (!user || leaderId !== user.id) return null;
    const idx = MEETING_STATUS_FLOW.indexOf(row.status);
    if (idx < 0 || row.status === 'completed') return null;
    const next = MEETING_STATUS_FLOW[idx + 1];
    const prev = MEETING_STATUS_FLOW[idx - 1];
    return (
      <span className="native-row-actions">
        {prev && (
          <Button size="xs" variant="ghost" aria-label={`回退到${MEETING_STATUS[prev]?.text}`}
            onClick={() => void changeStatus(row, prev)}>◀ 回退</Button>
        )}
        {next && (
          <Button size="xs" variant="ghost" aria-label={`推进到${MEETING_STATUS[next]?.text}`}
            onClick={() => void changeStatus(row, next)}>推进 ▶</Button>
        )}
      </span>
    );
  };

  const signatureSummary = (row: MeetingItem) => {
    const signed = row.signatures?.filter((s) => s.signed).length ?? 0;
    if (row.all_signed) return { text: '全部签收', color: 'lime' as const, signed };
    if (signed > 0) return { text: `已签收+${signed}人`, color: 'orange' as const, signed };
    return { text: '未签收', color: 'neutral' as const, signed };
  };

  const flowInfo = (row: MeetingItem) => {
    const leaderId = row.current_leader?.id ?? row.creator?.id;
    const idx = MEETING_STATUS_FLOW.indexOf(row.status);
    return {
      idx,
      prev: MEETING_STATUS_FLOW[idx - 1],
      next: MEETING_STATUS_FLOW[idx + 1],
      canOperate: !!user && (leaderId === user.id || isSystemAdmin) && row.status !== 'completed',
    };
  };

  const signOnView = async (row: MeetingItem) => {
    try {
      const res: any = await meetingApi.sign(row.id);
      setItems((prev) => prev.map((it) => it.id === row.id
        ? { ...it, signatures: res.signatures, all_signed: res.all_signed } : it));
    } catch { /* 签收失败不影响查看 */ }
  };
  const openDetail = (row: MeetingItem) => { void signOnView(row); setDetailId(row.id); };
  const openFeedback = (row: MeetingItem) => { void signOnView(row); navigate(`/meetings/${row.id}/feedback`); };
  const openEdit = (row: MeetingItem) => { void signOnView(row); navigate(`/meetings/${row.id}/edit`); };

  const openHandover = (row: MeetingItem) => {
    setHandoverRow(row);
    setHandoverUserId(null);
    setHandoverReason('');
  };
  const submitHandover = async () => {
    if (!handoverRow) return;
    if (!handoverUserId) { toast.error('请选择接收人'); return; }
    await meetingApi.transferLeader(handoverRow.id, handoverUserId, handoverReason || undefined);
    toast.success('会议负责人已整体移交，接收人将负责填写意见并推进会议状态');
    setHandoverRow(null);
    void load();
  };

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="page-card">
      <div className="section-title">会议管理</div>
      <div className="toolbar">
        {canCreateMeeting && hasPermission('/meetings/create') && (
          <Button variant="primary" leadingIcon={PlusOutlined as any} onClick={() => navigate('/meetings/create')}>发起会议</Button>
        )}
        {canCreateMeeting && hasPermission('/meetings/supplement') && (
          <Button variant="secondary" leadingIcon={CopyOutlined as any} onClick={() => navigate('/meetings/supplement')}>会议补录</Button>
        )}
        <Select
          aria-label="会议类别"
          placeholder="会议类别"
          className="filter-category"
          selectedKey={filters.category == null ? null : String(filters.category)}
          onSelectionChange={(k) => applyFilters({ category: k == null ? undefined : Number(k) })}
        >
          {categoryOptions(categories).map((o) => <SelectItem key={o.id} id={o.id}>{o.label}</SelectItem>)}
        </Select>
        <Select
          aria-label="会议状态"
          placeholder="会议状态"
          className="filter-status"
          selectedKey={filters.status ?? null}
          onSelectionChange={(k) => applyFilters({ status: k == null ? undefined : String(k) })}
        >
          {Object.entries(MEETING_STATUS).map(([value, item]) => <SelectItem key={value} id={value}>{item.text}</SelectItem>)}
        </Select>
        <div className="date-range">
          <DateTimePicker value={filters.dates?.[0] ?? ''} ariaLabel="开始日期" placeholder="开始日期"
            onChange={(v) => applyFilters({ dates: [v, filters.dates?.[1] ?? ''] })} />
          <span>至</span>
          <DateTimePicker value={filters.dates?.[1] ?? ''} ariaLabel="结束日期" placeholder="结束日期"
            onChange={(v) => applyFilters({ dates: [filters.dates?.[0] ?? '', v] })} />
        </div>
        <Input
          value={keywordText}
          onChange={setKeywordText}
          placeholder="搜索会议名称/地点"
          aria-label="搜索会议名称/地点"
          className="native-toolbar-search"
          onKeyDown={(e: any) => { if (e.key === 'Enter') applyFilters({ keyword: keywordText || undefined }); }}
        />
        <Button variant="secondary" onClick={() => applyFilters({ keyword: keywordText || undefined })}>搜索</Button>
        <Button variant="secondary" onClick={() => void load()}>刷新</Button>
      </div>

      {items.length ? (
        <div className="meeting-grid">
          {items.map((row) => (
            <div key={row.id} className={`meeting-card ${row.is_supplement ? 'supplement' : ''}`}>
              {row.is_supplement && <span className="supplement-badge">补录</span>}
              <div className="meeting-card-title">
                <a onClick={() => openDetail(row)}>{row.title}</a>
              </div>
              {row.is_supplement && (
                <div className="meeting-card-tags">
                  <Chip color="yellow" variant="caption" className="card-tag">补录</Chip>
                </div>
              )}
              <div className="meeting-card-meta">发起人：{row.creator?.real_name ?? '-'}</div>
              <div className="meeting-card-meta">时间：{formatDateTime(row.meeting_time_start)}</div>
              <div className="meeting-card-meta">参与人：{formatParticipants([
                ...(row.participants_detail?.leaders ?? []), ...(row.participants_detail?.members ?? []),
              ])}</div>
              {row.signatures?.length > 0 && (
                <div className="meeting-card-signatures">
                  <span className="sig-label">签收状态：</span>
                  <button className="sig-summary-trigger" onClick={() => setSignatureRow(row)}
                    title="点击查看人员/部门签收详情">
                    <Chip color={signatureSummary(row).color} variant="caption">{signatureSummary(row).text}</Chip>
                  </button>
                </div>
              )}
              <div className="meeting-card-actions">
                <button className="meeting-status-trigger" onClick={() => setFlowRow(row)} title="查看状态流转">
                  <MeetingStatusTag status={row.status} />
                </button>
                {statusButtons(row)}
                {(isSystemAdmin || (user && (row.current_leader?.id ?? row.creator?.id) === user.id)) && (
                  <Button size="xs" variant="ghost" className="card-action-transfer" leadingIcon={SwapOutlined as any} aria-label="流转会议" onClick={() => openHandover(row)} />
                )}
                <span style={{ flex: 1 }} />
                <Button size="xs" variant="ghost" className="card-action-view" leadingIcon={EyeOutlined as any} aria-label="查看详情" onClick={() => openDetail(row)} />
                <Button size="xs" variant="ghost" className="card-action-feedback" leadingIcon={MessageOutlined as any} aria-label="会议反馈" onClick={() => openFeedback(row)} />
                {canEditMeetings && (
                  <Button size="xs" variant="ghost" className="card-action-edit" leadingIcon={EditOutlined as any} aria-label="编辑" onClick={() => openEdit(row)} />
                )}
                {isSystemAdmin && (
                  <Button size="xs" variant="ghost" className="card-action-delete" leadingIcon={DeleteOutlined as any} aria-label="删除" onClick={() => setDeleteTarget(row)} />
                )}
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="native-empty">暂无会议数据</div>
      )}

      <div className="native-pager">
        <Button variant="secondary" size="small" disabled={page <= 1} onClick={() => changePage(page - 1)}>上一页</Button>
        <span>{page} / {totalPages}　共 {total} 条</span>
        <Button variant="secondary" size="small" disabled={page >= totalPages} onClick={() => changePage(page + 1)}>下一页</Button>
      </div>

      <MeetingDetailModal meetingId={detailId} open={detailId !== null} onClose={() => setDetailId(null)} />

      <Modal isOpen={handoverRow !== null} onOpenChange={(v) => { if (!v) setHandoverRow(null); }} size="md" aria-label="流转会议">
        <ModalHeader title={`流转会议 — ${handoverRow?.title ?? ''}`}
          description="移交后：会议负责人由接收人接替，接收人负责填写意见并推进会议状态，原负责人不再操作；发起人作为历史记录保留。" />
        <ModalBody>
          <div className="native-form-grid" style={{ gridTemplateColumns: '1fr' }}>
            <div className="native-field">
              <label className="native-field-label">接收人</label>
              <UserSelect value={handoverUserId === null ? [] : [handoverUserId]}
                onChange={(v) => setHandoverUserId(v[0] ?? null)}
                departmentIds={handoverScopeIds} onlyMeetingLeader single
                placeholder="输入姓名搜索参会负责人（本级或下级部门）" />
            </div>
            <div className="native-field">
              <label className="native-field-label">移交说明（可选）</label>
              <textarea className="native-textarea" rows={3} value={handoverReason}
                onChange={(e) => setHandoverReason(e.target.value)} placeholder="填写移交原因，便于流转追溯" />
            </div>
          </div>
        </ModalBody>
        <ModalFooter>
          <Button variant="secondary" onClick={() => setHandoverRow(null)}>取消</Button>
          <Button variant="primary" onClick={() => void submitHandover()}>确认移交</Button>
        </ModalFooter>
      </Modal>

      <AlertDialog
        isOpen={!!deleteTarget}
        onOpenChange={(v) => { if (!v) setDeleteTarget(null); }}
        title="确认删除会议"
        description={deleteTarget ? `确定删除「${deleteTarget.title}」吗？删除后不可恢复。` : ''}
        confirmLabel="删除"
        cancelLabel="取消"
        onConfirm={async () => {
          if (!deleteTarget) return;
          await meetingApi.remove(deleteTarget.id);
          toast.success('删除成功');
          setDeleteTarget(null);
          void load();
        }}
      />

      {/* 签收状态抽屉 */}
      <Drawer isOpen={signatureRow !== null} onOpenChange={(v) => { if (!v) setSignatureRow(null); }} placement="end"
        size="md" aria-label="签收状态">
        <DrawerHeader title="签收状态" description={signatureRow?.title ?? ''} />
        <DrawerBody>
          {signatureRow && (() => {
            const sigs = signatureRow.signatures ?? [];
            const summary = signatureSummary(signatureRow);
            const group = (title: string, rows: typeof sigs) => (
              <section className="signature-group">
                <h4>{title}（{rows.length}）</h4>
                {rows.length ? rows.map((s) => (
                  <div key={`${s.target_type}-${s.target_id}`} className="signature-row">
                    <div className="signature-row-head">
                      <b>{s.name ?? `#${s.target_id}`}</b>
                      <Chip color={s.signed ? 'lime' : 'neutral'} variant="caption">{s.signed ? '已签收' : '未签收'}</Chip>
                    </div>
                    <div className="signature-row-meta">
                      {s.signed
                        ? `签收人：${s.signer_name ?? '-'} · 签收时间：${formatDateTime(s.signed_at)}`
                        : '暂无签收记录'}
                    </div>
                  </div>
                )) : <div className="signature-empty">暂无</div>}
              </section>
            );
            return (
              <div className="signature-drawer">
                <div className="signature-drawer-summary">
                  <Chip color={summary.color} variant="caption">{summary.text}</Chip>
                  <span>共 {sigs.length} 项 · 已签收 {summary.signed} 项 · 未签收 {sigs.length - summary.signed} 项</span>
                </div>
                {group('人员签收', sigs.filter((s) => s.target_type === 'user'))}
                {group('部门签收', sigs.filter((s) => s.target_type === 'dept'))}
              </div>
            );
          })()}
        </DrawerBody>
        <DrawerFooter>
          <Button variant="secondary" onClick={() => setSignatureRow(null)}>关闭</Button>
        </DrawerFooter>
      </Drawer>

      {/* 状态流转抽屉 */}
      <Drawer isOpen={flowRow !== null} onOpenChange={(v) => { if (!v) setFlowRow(null); }} placement="end"
        size="sm" aria-label="会议状态流转">
        <DrawerHeader title="会议状态流转" description={flowRow?.title ?? ''} />
        <DrawerBody>
          {flowRow && (() => {
            const info = flowInfo(flowRow);
            return (
              <div className="status-flow-drawer">
                <p className="status-flow-note">
                  状态由当前负责人按下面顺序手动推进或回退，超管可直通操作；填写意见本身不自动改状态，另有「待召开 → 进行中」自动旁路。
                </p>
                <ol className="status-flow-list">
                  {MEETING_STATUS_FLOW.map((s, i) => (
                    <li key={s} className={i === info.idx ? 'is-current' : i < info.idx ? 'is-done' : ''}>
                      <span className="status-flow-dot">{i < info.idx ? '✓' : i + 1}</span>
                      <div className="status-flow-text">
                        <b>{MEETING_STATUS[s]?.text ?? s}</b>
                        <span>{STATUS_FLOW_DESC[s] ?? ''}</span>
                      </div>
                    </li>
                  ))}
                </ol>
                <div className="status-flow-actions">
                  {info.canOperate && info.prev && (
                    <Button variant="secondary" size="small"
                      onClick={() => { void changeStatus(flowRow, info.prev!); setFlowRow(null); }}>
                      回退到{MEETING_STATUS[info.prev]?.text}
                    </Button>
                  )}
                  {info.canOperate && info.next && (
                    <Button variant="primary" size="small"
                      onClick={() => { void changeStatus(flowRow, info.next!); setFlowRow(null); }}>
                      推进到{MEETING_STATUS[info.next]?.text}
                    </Button>
                  )}
                  {!info.canOperate && <span className="status-flow-hint">仅当前负责人或超管可推进/回退</span>}
                </div>
              </div>
            );
          })()}
        </DrawerBody>
        <DrawerFooter>
          <Button variant="secondary" onClick={() => setFlowRow(null)}>关闭</Button>
        </DrawerFooter>
      </Drawer>
    </div>
  );
}
