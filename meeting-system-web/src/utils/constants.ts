/** 状态标签统一定义：text 文案 / color AntD 语义色 / icon AntD 图标标识（见 StatusTags.STATUS_ICONS） */
export type StatusMeta = { text: string; color: string; icon?: string };

/** 会议状态闭环顺序：待召开 → 进行中 → 待流转 → 已反馈 → 已结束（可回退一步，已结束为终态） */
export const MEETING_STATUS: Record<string, StatusMeta> = {
  pending: { text: '待召开', color: 'default', icon: 'clock' },
  ongoing: { text: '进行中', color: 'blue', icon: 'loading' },
  pending_review: { text: '待流转', color: 'orange', icon: 'swap' },
  feedback_completed: { text: '已反馈', color: 'green', icon: 'check' },
  // 终态与「已反馈」使用不同色系，避免两态语义混淆
  completed: { text: '已结束', color: 'geekblue', icon: 'check' },
};
export const MEETING_STATUS_FLOW = ['pending', 'ongoing', 'pending_review', 'feedback_completed', 'completed'];

/** 意见状态（status 轨） */
export const OPINION_STATUS: Record<string, StatusMeta> = {
  pending: { text: '待处理', color: 'default', icon: 'clock' },
  received: { text: '已接收', color: 'success', icon: 'check' },
  returned: { text: '已退回', color: 'error', icon: 'rollback' },
  locked: { text: '已锁定', color: 'purple', icon: 'lock' },
};

/** 参会人状态（participant_status 轨） */
export const PARTICIPANT_STATUS: Record<string, StatusMeta> = {
  pending_sign: { text: '待签收', color: 'default', icon: 'file' },
  signed: { text: '已签收', color: 'processing', icon: 'check' },
  pending_feedback: { text: '待反馈', color: 'warning', icon: 'clock' },
  feedbacked: { text: '已反馈', color: 'success', icon: 'check' },
};

/** 参会部门指派状态 */
export const DEPT_ASSIGNMENT_STATUS: Record<string, StatusMeta> = {
  pending: { text: '待指派', color: 'orange', icon: 'clock' },
  assigned: { text: '已指派', color: 'success', icon: 'check' },
};

/** 流转记录「操作」中文映射（opinion_flow_records.action） */
export const FLOW_ACTION_LABEL: Record<string, string> = {
  create: '创建',
  submit: '提交',
  resubmit: '重新提交',
  return: '退回',
  lock: '锁定',
  unlock: '解锁',
  transfer: '转交',
  assign: '指派',
  sign: '签收',
  start_feedback: '开始反馈',
  submit_feedback: '提交反馈',
  fill: '填写',
  handover: '移交',
};

/** 流转记录「状态变化」中文映射：合并意见状态轨与参会人状态轨 */
export const FLOW_STATUS_LABEL: Record<string, string> = Object.fromEntries([
  ...Object.entries(OPINION_STATUS).map(([k, v]) => [k, v.text]),
  ...Object.entries(PARTICIPANT_STATUS).map(([k, v]) => [k, v.text]),
]);

export const FEEDBACK_METHODS = ['书面', '电话', '邮件', '现场'];
export const BUILD_ATTRIBUTES = ['新建', '改建', '扩建', '其他'];
export const ROAD_GRADES = ['主干路', '次干路', '支路', '快速路', '其他'];
