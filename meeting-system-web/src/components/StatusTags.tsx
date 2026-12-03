import { Chip, type ChipColor } from '@/components/base/badges/chip';
import {
  ClockCircleOutlined, CheckCircleOutlined, RollbackOutlined, LockOutlined,
  SwapOutlined, FileTextOutlined, LoadingOutlined,
} from '@ant-design/icons';
import type { ReactNode } from 'react';
import {
  MEETING_STATUS, OPINION_STATUS, PARTICIPANT_STATUS, DEPT_ASSIGNMENT_STATUS, type StatusMeta,
} from '@/utils/constants';

/** 图标标识统一映射为 AntD 图标组件 */
const STATUS_ICONS: Record<string, ReactNode> = {
  clock: <ClockCircleOutlined />,
  check: <CheckCircleOutlined />,
  rollback: <RollbackOutlined />,
  lock: <LockOutlined />,
  swap: <SwapOutlined />,
  file: <FileTextOutlined />,
  loading: <LoadingOutlined />,
};

/** AntD 颜色 → BoardUI Chip 颜色映射 */
const COLOR_MAP: Record<string, ChipColor> = {
  default: 'neutral',
  blue: 'blue',
  green: 'lime',
  success: 'lime',
  orange: 'orange',
  warning: 'yellow',
  red: 'rose',
  error: 'rose',
  purple: 'purple',
  geekblue: 'cyan',
  processing: 'blue',
  gold: 'yellow',
};

export type StatusKind = 'meeting' | 'opinion' | 'participant' | 'assignment';

const STATUS_MAPS: Record<StatusKind, Record<string, StatusMeta>> = {
  meeting: MEETING_STATUS,
  opinion: OPINION_STATUS,
  participant: PARTICIPANT_STATUS,
  assignment: DEPT_ASSIGNMENT_STATUS,
};

/** 统一状态标签：集中管理颜色、文案与图标，四类状态共用一套渲染逻辑 */
export function StatusTag({ status, kind = 'meeting', showIcon = true }: {
  status: string;
  kind?: StatusKind;
  showIcon?: boolean;
}) {
  const item = STATUS_MAPS[kind][status] ?? { text: status, color: 'default' };
  const icon = showIcon && item.icon ? STATUS_ICONS[item.icon] : null;
  const color = COLOR_MAP[item.color] ?? 'neutral';
  return (
    <Chip color={color} variant="caption" className="status-tag">
      {icon && <span className="status-tag-icon">{icon}</span>}
      {item.text}
    </Chip>
  );
}

export function MeetingStatusTag({ status }: { status: string }) {
  return <StatusTag status={status} kind="meeting" />;
}

export function OpinionStatusTag({ status }: { status: string }) {
  return <StatusTag status={status} kind="opinion" />;
}

export function ParticipantStatusTag({ status }: { status: string }) {
  return <StatusTag status={status} kind="participant" />;
}

export function AssignmentStatusTag({ status }: { status: string }) {
  return <StatusTag status={status} kind="assignment" />;
}
