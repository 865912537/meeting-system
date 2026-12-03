import request from './request';

export interface TreeNode {
  id: number;
  name: string;
  parent_id: number | null;
  children?: TreeNode[];
  [key: string]: unknown;
}

export const departmentApi = {
  list: () => request.get('/departments'),
  tree: (activeOnly = false) => request.get<TreeNode[]>(`/departments/tree?active_only=${activeOnly}`),
  children: (id: number) => request.get(`/departments/${id}/children`),
  create: (data: Record<string, unknown>) => request.post('/departments', data),
  update: (id: number, data: Record<string, unknown>) => request.put(`/departments/${id}`, data),
  remove: (id: number) => request.delete(`/departments/${id}`),
};

export interface CategoryField {
  id?: number;
  category_id?: number;
  field_key: string;
  label: string;
  field_type: 'text' | 'textarea' | 'date' | 'file' | 'select';
  options: string[];
  required: boolean;
  placeholder: string | null;
  sort_order: number;
  is_active: boolean;
  value?: unknown;
}

export const categoryApi = {
  list: () => request.get('/meeting-categories'),
  tree: () => request.get<TreeNode[]>('/meeting-categories/tree'),
  get: (id: number) => request.get(`/meeting-categories/${id}`),
  create: (data: Record<string, unknown>) => request.post('/meeting-categories', data),
  update: (id: number, data: Record<string, unknown>) => request.put(`/meeting-categories/${id}`, data),
  remove: (id: number) => request.delete(`/meeting-categories/${id}`),
  fields: (categoryId: number) => request.get<CategoryField[]>(`/meeting-categories/${categoryId}/fields`),
  saveFields: (categoryId: number, fields: CategoryField[]) =>
    request.put<CategoryField[]>(`/meeting-categories/${categoryId}/fields`, { fields }),
};

export interface UserItem {
  id: number;
  username: string;
  real_name: string;
  department_id: number;
  role_id: number;
  role_ids: number[];
  phone: string;
  is_active: boolean;
  is_super_admin?: boolean;
  department?: { id: number; name: string } | null;
  department_name?: string | null;
  role?: { id: number; name: string; code: string; is_dept_leader?: boolean; is_meeting_leader?: boolean } | null;
  roles?: { id: number; name: string; code: string; is_dept_leader?: boolean; is_meeting_leader?: boolean }[];
  is_meeting_leader?: boolean;
}

export const userApi = {
  list: (params: Record<string, unknown>) => request.get('/users', { params }),
  search: (keyword: string, limit = 50) => request.get<UserItem[]>('/users/search', { params: { keyword, limit } }),
  get: (id: number) => request.get(`/users/${id}`),
  create: (data: Record<string, unknown>) => request.post('/users', data),
  update: (id: number, data: Record<string, unknown>) => request.put(`/users/${id}`, data),
  remove: (id: number) => request.delete(`/users/${id}`),
};

export const roleApi = {
  list: () => request.get('/roles'),
  get: (id: number) => request.get(`/roles/${id}`),
  create: (data: Record<string, unknown>) => request.post('/roles', data),
  update: (id: number, data: Record<string, unknown>) => request.put(`/roles/${id}`, data),
  remove: (id: number) => request.delete(`/roles/${id}`),
  permissions: (id: number) => request.get(`/roles/${id}/permissions`),
  setPermissions: (id: number, permission_ids: number[]) =>
    request.put(`/roles/${id}/permissions`, { permission_ids }),
  permissionTree: () => request.get<TreeNode[]>('/permissions/tree'),
};

export const configApi = {
  get: () => request.get<Record<string, string>>('/system-config'),
  update: (configs: Record<string, string>) => request.put('/system-config', { configs }),
};
