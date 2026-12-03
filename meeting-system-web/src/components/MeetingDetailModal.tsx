import { useEffect, useState } from 'react';
import { Modal, ModalHeader, ModalBody } from '@/components/base/modal/modal';
import { Chip } from '@/components/base/badges/chip';
import { meetingApi } from '@/api/meetings';
import { attachmentApi } from '@/api/opinions';
import { MeetingStatusTag } from './StatusTags';
import { formatDateTime, formatFileSize } from '@/utils/format';

interface Props { meetingId: number | null; open: boolean; onClose: () => void; }

export default function MeetingDetailModal({ meetingId, open, onClose }: Props) {
  const [data, setData] = useState<Record<string, any> | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (open && meetingId) {
      setLoading(true);
      meetingApi.get(meetingId).then(async (d: any) => {
        const fileFields = (d.custom_fields ?? []).filter((f: any) => f.field_type === 'file');
        const fieldFiles: Record<string, any[]> = {};
        for (const f of fileFields) {
          if (!d.project_info?.id) break;
          const res: any = await attachmentApi.list('project_info', d.project_info.id, f.field_key).catch(() => null);
          fieldFiles[f.field_key] = res?.items ?? [];
        }
        setData({ ...d, field_files: fieldFiles });
      }).finally(() => setLoading(false));
    } else {
      setData(null);
    }
  }, [open, meetingId]);

  const item = (label: string, value: React.ReactNode, full = false) => (
    <div className={`native-desc-item ${full ? 'is-full' : ''}`} key={label}>
      <span className="native-desc-label">{label}</span>
      <span className="native-desc-value">{value ?? '-'}</span>
    </div>
  );

  return (
    <Modal isOpen={open} onOpenChange={(v) => { if (!v) onClose(); }} size="xl" aria-label="会议详情">
      <ModalHeader title="会议详情" />
      <ModalBody>
        {loading && <div className="native-empty">加载中…</div>}
        {!loading && data && (
          <>
            <div className="native-desc-grid">
              {item('会议名称', data.title, true)}
              {item('会议时间', `${formatDateTime(data.meeting_time_start)} ~ ${formatDateTime(data.meeting_time_end)}`)}
              {item('会议地点', data.location)}
              {item('主审人(发起)单位', data.review_unit)}
              {item('会议联络人', data.liaison)}
              {item('指派领导', data.assigned_leader)}
              {item('会议类别', data.category)}
              {item('会议类型', data.is_supplement
                ? <Chip color="orange" variant="caption">补录会议（{data.supplement_reason}）</Chip>
                : <Chip color="blue" variant="caption">正常会议</Chip>)}
              {item('会议状态', <MeetingStatusTag status={data.status} />)}
              {item('发起人', data.creator?.real_name)}
            </div>

            <div className="native-card-title" style={{ marginTop: 20 }}>会议人员</div>
            <div className="native-desc-grid">
              {item('参会负责人', (data.personnel ?? []).filter((p: any) => p.role_type === 'leader').map((p: any) => p.real_name).join('、'))}
              {item('参会人', (data.personnel ?? []).filter((p: any) => p.role_type === 'member' && p.dept_assignment_id == null).map((p: any) => p.real_name).join('、'))}
              {!!data.dept_assignments?.length && item('参会部门（部门负责人指派）',
                (data.dept_assignments ?? []).map((a: any) => (
                  <div key={a.id}>
                    {a.department_name}：{a.status === 'pending'
                      ? <Chip color="orange" variant="caption">待指派</Chip>
                      : (a.assigned_names?.join('、') || '已指派')}
                  </div>
                )), true)}
            </div>

            <div className="native-card-title" style={{ marginTop: 20 }}>基础信息</div>
            {data.custom_fields?.length ? (
              <div className="native-desc-grid">
                {(data.custom_fields ?? []).map((f: any) => item(f.label,
                  f.field_type === 'file'
                    ? ((data.field_files?.[f.field_key] ?? []).length
                      ? (data.field_files[f.field_key] ?? []).map((a: any) => (
                        <div key={a.id}>
                          <a href="#" onClick={(e) => { e.preventDefault(); attachmentApi.download(a.id, a.file_name); }}>📎 {a.file_name}</a>
                          <span className="text-secondary">({formatFileSize(a.file_size)})</span>
                        </div>
                      )) : '-')
                    : (f.value || '-'),
                  f.field_type === 'textarea' || f.field_type === 'file'))}
              </div>
            ) : <div className="text-secondary" style={{ padding: '12px 0' }}>该类别未配置基础数据字段</div>}
          </>
        )}
      </ModalBody>
    </Modal>
  );
}
