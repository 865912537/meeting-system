import request from './request';

export interface MeetingItem {
  id: number;
  title: string;
  meeting_time_start: string;
  meeting_time_end: string;
  location: string;
  review_unit: string;
  liaison: string | null;
  assigned_leader: string | null;
  category_id: number;
  category: string | null;
  status: string;
  supplement_reason: string | null;
  is_supplement: boolean;
  creator: { id: number; real_name: string } | null;
  current_leader_id: number | null;
  current_leader: { id: number; real_name: string } | null;
  department: { id: number; name: string } | null;
  participants: string;
  participants_detail: { leaders: string[]; members: string[] };
  has_feedback: boolean;
  signatures: MeetingSignature[];
  all_signed: boolean;
  created_at: string;
}

export interface MeetingSignature {
  target_type: 'dept' | 'user';
  target_id: number;
  name: string | null;
  signed: boolean;
  signer_name: string | null;
  signed_at: string | null;
}

export interface PageData<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export const meetingApi = {
  list: (params: Record<string, unknown>) => request.get<PageData<MeetingItem>>('/meetings', { params }),
  get: (id: number) => request.get(`/meetings/${id}`),
  create: (data: Record<string, unknown>) => request.post('/meetings', data),
  supplement: (data: Record<string, unknown>) => request.post('/meetings/supplement', data),
  update: (id: number, data: Record<string, unknown>) => request.put(`/meetings/${id}`, data),
  remove: (id: number) => request.delete(`/meetings/${id}`),
  updateStatus: (id: number, status: string) => request.put(`/meetings/${id}/status`, { status }),
  transferLeader: (id: number, toUserId: number, reason?: string) =>
    request.put(`/meetings/${id}/transfer-leader`, { to_user_id: toUserId, reason }),
  sign: (id: number) => request.post(`/meetings/${id}/sign`),
};
