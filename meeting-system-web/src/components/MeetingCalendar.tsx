import { useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  CalendarOutlined, ClockCircleOutlined, CloseOutlined, EnvironmentOutlined,
  LeftOutlined, RightOutlined, TeamOutlined, UserOutlined,
} from '@ant-design/icons';
import { Chip, type ChipColor } from '@/components/base/badges/chip';
import { Button } from '@/components/base/buttons/button';
import { meetingApi, type MeetingItem } from '@/api/meetings';
import { usePermission } from '@/hooks/usePermission';
import { useNavigate } from 'react-router-dom';
import { MEETING_STATUS } from '@/utils/constants';

const EVENT_COLORS: Record<string, ChipColor> = {
  pending: 'neutral',
  ongoing: 'blue',
  pending_review: 'orange',
  feedback_completed: 'lime',
  completed: 'cyan',
};

function dateKey(date: Date) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
}

/** 右侧抽屉中的月历：按月查看当前用户已发起的会议，点击标签查看会议详情。 */
export default function MeetingCalendar({ onClose }: { onClose?: () => void }) {
  const { user } = usePermission();
  const navigate = useNavigate();
  const [meetings, setMeetings] = useState<MeetingItem[]>([]);
  const [cursor, setCursor] = useState(() => new Date());
  const [activeDay, setActiveDay] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [detail, setDetail] = useState<MeetingItem | null>(null);

  useEffect(() => {
    if (!user?.id) return;
    // 接口无 creator 筛选参数，page_size 上限 100，前端按发起人过滤
    meetingApi.list({ page: 1, page_size: 100 }).then((res) => {
      setMeetings((res?.items ?? []).filter((m) => m.creator?.id === user.id));
    }).catch(() => setMeetings([]));
  }, [user?.id]);

  const byDay = useMemo(() => {
    const map = new Map<string, MeetingItem[]>();
    meetings.forEach((m) => {
      const key = (m.meeting_time_start || '').slice(0, 10);
      if (!key) return;
      const list = map.get(key) ?? [];
      list.push(m);
      map.set(key, list);
    });
    return map;
  }, [meetings]);

  const year = cursor.getFullYear();
  const month = cursor.getMonth();
  const monthPrefix = `${year}-${String(month + 1).padStart(2, '0')}`;
  const todayKey = dateKey(new Date());
  const firstWeekday = new Date(year, month, 1).getDay();
  const gridStart = new Date(year, month, 1 - firstWeekday);
  const cells = Array.from({ length: 42 }, (_, i) => {
    const date = new Date(gridStart.getFullYear(), gridStart.getMonth(), gridStart.getDate() + i);
    const key = dateKey(date);
    return { key, day: date.getDate(), muted: date.getMonth() !== month };
  });
  const monthCount = meetings.filter((m) => (m.meeting_time_start || '').slice(0, 7) === monthPrefix).length;

  const upcoming = useMemo(() => {
    const now = `${todayKey}T${String(new Date().getHours()).padStart(2, '0')}:${String(new Date().getMinutes()).padStart(2, '0')}`;
    return meetings
      .filter((m) => (m.meeting_time_start || '').slice(0, 16) >= now)
      .sort((a, b) => (a.meeting_time_start || '').localeCompare(b.meeting_time_start || ''))
      .slice(0, 5);
  }, [meetings, todayKey]);

  const list = activeDay ? (byDay.get(activeDay) ?? []) : upcoming;
  const listTitle = activeDay ? `${activeDay} 的会议（${list.length}）` : '近期会议';

  const openDetail = (meeting: MeetingItem) => {
    setActiveDay((meeting.meeting_time_start || '').slice(0, 10));
    setDetail(meeting);
  };

  const goTo = (path: string) => {
    setDetail(null);
    onClose?.();
    navigate(path);
  };

  return (
    <div className="calendar-drawer-content">
      <div className="cal-toolbar">
        <div className="cal-toolbar-nav">
          <button className="cal-today" onClick={() => { setCursor(new Date()); setActiveDay(todayKey); }}>今天</button>
          <button className="cal-nav" aria-label="上个月" onClick={() => setCursor(new Date(year, month - 1, 1))}><LeftOutlined /></button>
          <strong className="cal-month-title">{year} 年 {month + 1} 月</strong>
          <button className="cal-nav" aria-label="下个月" onClick={() => setCursor(new Date(year, month + 1, 1))}><RightOutlined /></button>
        </div>
        <Chip color="blue" variant="caption">本月已发起 {monthCount} 场</Chip>
      </div>

      <div className="cal-weekdays">
        {['周日', '周一', '周二', '周三', '周四', '周五', '周六'].map((w) => <span key={w}>{w}</span>)}
      </div>
      <div className="cal-grid">
        {cells.map((cell) => {
          const dayMeetings = byDay.get(cell.key) ?? [];
          const isExpanded = !!expanded[cell.key];
          const visible = isExpanded ? dayMeetings : dayMeetings.slice(0, 2);
          return (
            <div
              key={cell.key}
              className={`cal-cell${cell.muted ? ' is-muted' : ''}${cell.key === todayKey ? ' is-today' : ''}${cell.key === activeDay ? ' is-active' : ''}`}
              onClick={() => setActiveDay(cell.key)}
            >
              <div className="cal-cell-top">
                <span className="cal-daynum">{cell.day}</span>
                {cell.key === todayKey && <span className="cal-today-dot" />}
              </div>
              <div className="cal-cell-events">
                {visible.map((m) => (
                  <button
                    key={m.id}
                    className={`cal-event cal-event-${EVENT_COLORS[m.status] ?? 'neutral'}`}
                    title={m.title}
                    onClick={(e) => { e.stopPropagation(); openDetail(m); }}
                  >
                    <span>{(m.meeting_time_start || '').slice(11, 16)}</span>
                    <span className="cal-event-title">{m.title}</span>
                  </button>
                ))}
                {dayMeetings.length > 2 && (
                  <button
                    className="cal-more"
                    onClick={(e) => { e.stopPropagation(); setExpanded((prev) => ({ ...prev, [cell.key]: !prev[cell.key] })); }}
                  >
                    {isExpanded ? '收起' : `+${dayMeetings.length - 2} more`}
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>

      <div className="cal-list-section">
        <div className="cal-list-head">
          <strong>{listTitle}</strong>
          {activeDay && <button className="cal-clear-day" onClick={() => setActiveDay(null)}>查看近期会议</button>}
        </div>
        {list.length ? (
          <div className="cal-list">
            {list.map((m) => (
              <button key={m.id} className="cal-list-item" onClick={() => openDetail(m)}>
                <span className="cal-list-bar" />
                <span className="cal-list-main">
                  <b>{m.title}</b>
                  <span>{(m.meeting_time_start || '').slice(0, 16).replace('T', ' ')} · {m.location || '未填写地点'}</span>
                </span>
                <Chip color={EVENT_COLORS[m.status] ?? 'neutral'} variant="caption">
                  {MEETING_STATUS[m.status]?.text ?? m.status}
                </Chip>
              </button>
            ))}
          </div>
        ) : (
          <div className="cal-list-empty">暂无会议安排</div>
        )}
      </div>

      {detail && createPortal(
        <div className="cal-event-overlay" onMouseDown={(e) => { if (e.target === e.currentTarget) setDetail(null); }}>
          <div className="cal-event-card" role="dialog" aria-label="会议详情">
            <div className="cal-event-card-head">
              <div className="cal-event-card-icon"><CalendarOutlined /></div>
              <div>
                <h3>{detail.title}</h3>
                <p>{(detail.meeting_time_start || '').slice(0, 10)} · {detail.category || '未分类'}</p>
              </div>
              <button className="cal-event-close" aria-label="关闭" onClick={() => setDetail(null)}><CloseOutlined /></button>
            </div>
            <div className="cal-event-card-body">
              <div className="cal-event-row"><ClockCircleOutlined /><span>时间</span><b>{(detail.meeting_time_start || '').slice(11, 16)} - {(detail.meeting_time_end || '').slice(11, 16)}</b></div>
              <div className="cal-event-row"><EnvironmentOutlined /><span>地点</span><b>{detail.location || '未填写'}</b></div>
              <div className="cal-event-row"><UserOutlined /><span>发起人</span><b>{detail.creator?.real_name ?? '-'}</b></div>
              <div className="cal-event-row"><UserOutlined /><span>当前负责人</span><b>{detail.current_leader?.real_name ?? detail.creator?.real_name ?? '-'}</b></div>
              <div className="cal-event-row"><TeamOutlined /><span>参会人员</span><b>
                {[...(detail.participants_detail?.leaders ?? []), ...(detail.participants_detail?.members ?? [])].join('、') || detail.participants || '-'}
              </b></div>
              <div className="cal-event-row"><CalendarOutlined /><span>审查单位</span><b>{detail.review_unit || '-'}</b></div>
              <div className="cal-event-status">
                <Chip color={EVENT_COLORS[detail.status] ?? 'neutral'} variant="caption">
                  {MEETING_STATUS[detail.status]?.text ?? detail.status}
                </Chip>
              </div>
            </div>
            <div className="cal-event-card-foot">
              <Button variant="primary" size="small" onClick={() => goTo('/')}>查看会议</Button>
              <Button variant="secondary" size="small" onClick={() => goTo(`/meetings/${detail.id}/feedback`)}>查看反馈</Button>
              <Button variant="ghost" size="small" onClick={() => setDetail(null)}>关闭</Button>
            </div>
          </div>
        </div>,
        document.body,
      )}
    </div>
  );
}
