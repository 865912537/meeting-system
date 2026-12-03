import request from './request';
import type { CategoryField } from './organization';

/** 会议草稿：一个账号仅一份，重复保存即覆盖。 */
export interface MeetingDraft {
  id: number;
  mode: 'create' | 'supplement' | 'edit';
  edit_id: number | null;
  category_id: number | null;
  form_data: Record<string, any>;
  custom_fields: CategoryField[];
  created_at: string;
  updated_at: string;
}

export interface DraftPayload {
  mode: 'create' | 'supplement' | 'edit';
  edit_id?: number | null;
  category_id?: number | null;
  form_data: Record<string, any>;
  custom_fields: CategoryField[];
}

/** 默认每 5 分钟自动保存一次草稿。 */
export const AUTO_SAVE_INTERVAL_MS = 5 * 60 * 1000;

export const draftApi = {
  get: () => request.get<MeetingDraft | null>('/drafts'),
  save: (data: DraftPayload) => request.put<MeetingDraft>('/drafts', data),
  remove: () => request.delete<null>('/drafts'),
};
