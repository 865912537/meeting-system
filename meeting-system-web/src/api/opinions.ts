import request from './request';

export interface MemberOpinion {
  id: number;
  meeting_id: number;
  review_unit: string;
  review_unit_id?: number | null;
  reviewer: string | null;
  reviewer_id?: number | null;
  reviewer_name?: string | null;
  review_unit_name?: string | null;
  is_supplement?: boolean;
  content: string;
  feedback_at: string | null;
  status: 'pending' | 'received' | 'returned' | 'locked';
  participant_status: 'pending_sign' | 'signed' | 'pending_feedback' | 'feedbacked';
  return_reason: string | null;
  creator_id: number;
  creator_name: string | null;
  department_name: string | null;
  attachments: Attachment[];
  can_edit: boolean;
  can_delete: boolean;
  can_submit: boolean;
  can_return: boolean;
  can_lock: boolean;
  can_unlock: boolean;
  can_transfer: boolean;
  can_sign: boolean;
  can_start_feedback: boolean;
  can_submit_feedback: boolean;
}

export interface LeaderOpinion {
  id: number;
  meeting_id: number;
  review_unit: string;
  review_unit_id?: number | null;
  reviewer: string | null;
  reviewer_id?: number | null;
  reviewer_name?: string | null;
  creator_id: number;
  creator_name?: string | null;
  content: string;
  feedback_at: string | null;
  status: 'pending' | 'received';
  participant_status: 'pending_sign' | 'signed' | 'pending_feedback' | 'feedbacked';
  signed_at?: string | null;
  attachments: Attachment[];
  can_edit: boolean;
  can_delete: boolean;
  can_transfer: boolean;
  can_sign: boolean;
  can_submit_feedback: boolean;
}

export interface Attachment {
  id: number;
  file_name: string;
  file_size: number;
  file_type: string;
  created_at: string;
}

export interface DeptAssignment {
  id: number;
  meeting_id: number;
  department_id: number;
  role_type: string;
  status: 'pending' | 'assigned';
  assigned_by: number | null;
  assigned_at: string | null;
  department_name: string | null;
  assigner_name: string | null;
  assigned_names: string[];
  can_assign: boolean;
}

export interface FeedbackDetail {
  meeting: Record<string, unknown>;
  dept_assignments?: DeptAssignment[];
  leader_opinions: LeaderOpinion[];
  feedback_units: Array<Record<string, unknown>>;
  member_opinions: MemberOpinion[];
  project_info: (Record<string, unknown> & { attachments: Attachment[] }) | null;
  custom_fields?: Array<Record<string, unknown> & { field_key: string; label: string; field_type: string; value: unknown }>;
  field_files?: Record<string, Attachment[]>;
  flow_records: Array<Record<string, unknown>>;
}

export const feedbackApi = {
  detail: (meetingId: number) => request.get<FeedbackDetail>(`/meetings/${meetingId}/feedback`),
  deptAssignments: (meetingId: number) => request.get<DeptAssignment[]>(`/meetings/${meetingId}/dept-assignments`),
  assignDept: (meetingId: number, assignmentId: number, userIds: number[]) =>
    request.post(`/meetings/${meetingId}/dept-assignments/${assignmentId}/assign`, { user_ids: userIds }),
  addLeader: (meetingId: number, data: Record<string, unknown>) =>
    request.post(`/meetings/${meetingId}/leader-opinions`, data),
  updateLeader: (id: number, data: Record<string, unknown>) => request.put(`/leader-opinions/${id}`, data),
  removeLeader: (id: number) => request.delete(`/leader-opinions/${id}`),
  transferLeader: (id: number, to_user_id: number, reason?: string) =>
    request.put(`/leader-opinions/${id}/transfer`, { to_user_id, reason }),
  signLeader: (id: number) => request.put(`/leader-opinions/${id}/sign`),
  submitLeaderFeedback: (id: number) => request.put(`/leader-opinions/${id}/submit-feedback`),
  leaderFlowRecords: (id: number) => request.get(`/leader-opinions/${id}/flow-records`),
  addUnit: (meetingId: number, data: Record<string, unknown>) =>
    request.post(`/meetings/${meetingId}/feedback-units`, data),
  updateUnit: (id: number, data: Record<string, unknown>) => request.put(`/feedback-units/${id}`, data),
  removeUnit: (id: number) => request.delete(`/feedback-units/${id}`),
  addMember: (meetingId: number, data: Record<string, unknown>) =>
    request.post(`/meetings/${meetingId}/member-opinions`, data),
  updateMember: (id: number, data: Record<string, unknown>) => request.put(`/member-opinions/${id}`, data),
  removeMember: (id: number) => request.delete(`/member-opinions/${id}`),
  transfer: (id: number, to_user_id: number, reason?: string) =>
    request.put(`/member-opinions/${id}/transfer`, { to_user_id, reason }),
  submit: (id: number) => request.put(`/member-opinions/${id}/submit`),
  return: (id: number, return_reason: string) => request.put(`/member-opinions/${id}/return`, { return_reason }),
  lock: (id: number) => request.put(`/member-opinions/${id}/lock`),
  unlock: (id: number) => request.put(`/member-opinions/${id}/unlock`),
  sign: (id: number) => request.put(`/member-opinions/${id}/sign`),
  startFeedback: (id: number) => request.put(`/member-opinions/${id}/start-feedback`),
  submitFeedback: (id: number) => request.put(`/member-opinions/${id}/submit-feedback`),
  flowRecords: (id: number) => request.get(`/member-opinions/${id}/flow-records`),
};

export const attachmentApi = {
  upload: (file: File, relatedType: string, relatedId: number, fieldKey?: string) => {
    const form = new FormData();
    form.append('file', file);
    form.append('related_type', relatedType);
    form.append('related_id', String(relatedId));
    if (fieldKey) form.append('field_key', fieldKey);
    return request.post('/attachments/upload', form, { headers: { 'Content-Type': 'multipart/form-data' } });
  },
  list: (relatedType: string, relatedId: number, fieldKey?: string) =>
    request.get('/attachments', { params: { related_type: relatedType, related_id: relatedId, ...(fieldKey ? { field_key: fieldKey } : {}) } }),
  remove: (id: number) => request.delete(`/attachments/${id}`),
  downloadUrl: (id: number) => `/api/v1/attachments/${id}/download`,
  download: (id: number, fileName: string) => request.download(`/attachments/${id}/download`, fileName),
};

export const logApi = {
  list: (params: Record<string, unknown>) => request.get('/operation-logs', { params }),
  statistics: (params: Record<string, unknown>) => request.get('/operation-logs/statistics', { params }),
  exportUrl: (format = 'csv') => `/api/v1/operation-logs/export?format=${format}`,
  export: (format = 'csv') => request.download(`/operation-logs/export?format=${format}`, `operation_logs.${format}`),
};
