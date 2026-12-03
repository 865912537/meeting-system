import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '@/components/base/buttons/button';
import { Avatar } from '@/components/base/avatar/avatar';
import { Chip } from '@/components/base/badges/chip';
import { meetingApi, type MeetingItem } from '@/api/meetings';
import { usePermission } from '@/hooks/usePermission';
import { MEETING_STATUS } from '@/utils/constants';

type Filter = 'all' | 'todo' | 'created';

/** 顶栏铃铛的通知抽屉：按当前用户整理与自己相关的会议动态。 */
export default function NotificationPanel({ onClose }: { onClose?: () => void }) {
  const { user, isSuperAdmin } = usePermission();
  const navigate = useNavigate();
  const [items, setItems] = useState<MeetingItem[]>([]);
  const [filter, setFilter] = useState<Filter>('all');
  // 已读状态按用户维度持久化：抽屉关闭/页面刷新后不再变回未读
  const readStorageKey = `meeting_notification_read_${user?.id ?? 'guest'}`;
  const [readIds, setReadIds] = useState<number[]>(() => {
    try {
      const raw = localStorage.getItem(readStorageKey);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed.map(Number).filter(Number.isFinite) : [];
    } catch {
      return [];
    }
  });

  useEffect(() => {
    try { localStorage.setItem(readStorageKey, JSON.stringify(readIds)); } catch { /* 隐私模式下忽略 */ }
  }, [readIds, readStorageKey]);

  useEffect(() => {
    const raw = localStorage.getItem(readStorageKey);
    try {
      const parsed = raw ? JSON.parse(raw) : [];
      setReadIds(Array.isArray(parsed) ? parsed.map(Number).filter(Number.isFinite) : []);
    } catch {
      setReadIds([]);
    }
  }, [readStorageKey]);

  useEffect(() => {
    meetingApi.list({ page: 1, page_size: 100 }).then((res) => setItems(res?.items ?? [])).catch(() => setItems([]));
  }, []);

  const related = useMemo(() => {
    const name = user?.real_name ?? '';
    return items.filter((m) => {
      if (isSuperAdmin) return true;
      return m.creator?.id === user?.id
        || m.current_leader?.id === user?.id
        || (m.participants_detail?.leaders ?? []).includes(name)
        || (m.participants_detail?.members ?? []).includes(name);
    });
  }, [items, user?.id, user?.real_name, isSuperAdmin]);

  const unread = related.filter((m) => !readIds.includes(m.id)).length;
  const shown = related.filter((m) => {
    if (filter === 'created') return m.creator?.id === user?.id;
    if (filter === 'todo') return m.status !== 'completed' && !m.all_signed;
    return true;
  });

  const openMeeting = (meeting: MeetingItem) => {
    setReadIds((prev) => (prev.includes(meeting.id) ? prev : [...prev, meeting.id]));
    onClose?.();
    navigate(`/meetings/${meeting.id}/feedback`);
  };

  return (
    <div className="notification-panel">
      <div className="notification-toolbar">
        <span className="notification-unread">共 {unread} 条未读</span>
        <button className="notification-read-all" disabled={unread === 0}
          onClick={() => setReadIds((prev) => Array.from(new Set([...prev, ...related.map((m) => m.id)])))}>
          {unread === 0 ? '已全部读完' : '标记全部已读'}
        </button>
      </div>
      <div className="notification-tabs">
        {([
          ['all', '全部', related.length],
          ['todo', '待处理', related.filter((m) => m.status !== 'completed' && !m.all_signed).length],
          ['created', '我发起的', related.filter((m) => m.creator?.id === user?.id).length],
        ] as Array<[Filter, string, number]>).map(([key, label, count]) => (
          <button key={key} className={filter === key ? 'is-active' : ''} onClick={() => setFilter(key)}>
            {label} <span>{count}</span>
          </button>
        ))}
      </div>
      <div className="notification-list">
        {shown.length ? shown.map((m) => (
          <button key={m.id} className={`notification-item${readIds.includes(m.id) ? ' is-read' : ''}`} onClick={() => openMeeting(m)}>
            <Avatar size="sm" color="blue" initials={(m.creator?.real_name ?? '会').slice(0, 1)} />
            <span className="notification-body">
              <span className="notification-item-head">
                <b>{m.title}</b>
                <time>{(m.created_at || m.meeting_time_start || '').slice(5, 16).replace('T', ' ')}</time>
              </span>
              <span className="notification-desc">
                {m.all_signed ? '会议信息已更新，点击查看会议反馈' : '会议待签收/反馈，点击查看并办理'}
              </span>
              <span className="notification-actions">
                <Chip color="blue" variant="caption">{MEETING_STATUS[m.status]?.text ?? m.status}</Chip>
                <span className="notification-link">查看反馈</span>
              </span>
            </span>
          </button>
        )) : <div className="notification-empty">暂无相关通知</div>}
      </div>
      <div className="notification-footer">
        <Button variant="secondary" size="small" onClick={onClose}>关闭</Button>
      </div>
    </div>
  );
}
