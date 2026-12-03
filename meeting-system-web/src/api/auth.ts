import request from './request';

export interface LoginResult {
  access_token: string;
  token_type: string;
  user: UserProfile;
}

export interface RoleInfo {
  id: number;
  name: string;
  code: string;
  description?: string;
  is_dept_leader?: boolean;
  is_meeting_leader?: boolean;
}

export interface UserProfile {
  id: number;
  username: string;
  real_name: string;
  department_id: number;
  role_id: number;
  role_ids: number[];
  phone: string;
  is_super_admin?: boolean;
  department: { id: number; name: string; code: string; level: number } | null;
  role: RoleInfo | null;
  roles: RoleInfo[];
  permissions: string[];
}

export const authApi = {
  login: (username: string, password: string) =>
    request.post<LoginResult>('/auth/login', { username, password }),
  logout: () => request.post('/auth/logout'),
  me: () => request.get<UserProfile>('/auth/me'),
  changePassword: (old_password: string, new_password: string) =>
    request.put('/auth/password', { old_password, new_password }),
};
