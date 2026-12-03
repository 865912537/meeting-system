import { useAppSelector } from '@/store/hooks';

export function usePermission() {
  const user = useAppSelector((state) => state.auth.user);
  const isLoggedIn = useAppSelector((state) => state.auth.isLoggedIn);
  const permissions = user?.permissions ?? [];
  const roles = user?.roles?.length ? user.roles : (user?.role ? [user.role] : []);
  const roleCodes = roles.map((r) => r.code).filter(Boolean);
  const roleCode = roleCodes[0] ?? '';
  const deptLevel = user?.department?.level ?? 99;
  // 内置超级管理员：users 表 id=1 且 username='admin'，最高权限且不依赖角色表
  const isSuperAdmin = user?.is_super_admin === true || (user?.id === 1 && user?.username === 'admin');

  return {
    user,
    isLoggedIn,
    roles,
    roleCodes,
    roleCode,
    deptLevel,
    permissions,
    isSuperAdmin,
    hasPermission: (code: string) => isSuperAdmin || permissions.includes(code),
    isSystemAdmin: isSuperAdmin || roleCodes.includes('system_admin'),
    isAdmin: isSuperAdmin || roleCodes.some((code) => code === 'system_admin' || code === 'admin'),
    isDeptLeader: isSuperAdmin || roles.some((r) => !!r.is_dept_leader)
      || roleCodes.some((code) => code === 'system_admin' || code === 'admin'),
    isMeetingLeader: isSuperAdmin || roles.some((r) => !!r.is_meeting_leader)
      || roleCodes.some((code) => code === 'system_admin' || code === 'admin'),
    canCreateMeeting: isSuperAdmin || roleCodes.some((code) => ['system_admin', 'admin', 'reporter'].includes(code)),
    canManageOrg: isSuperAdmin || roleCodes.some((code) => code === 'system_admin' || code === 'admin'),
    canManageSystem: isSuperAdmin || roleCodes.includes('system_admin'),
    canEditDepartments: isSuperAdmin || permissions.includes('/departments:edit'),
    canEditUsers: isSuperAdmin || permissions.includes('/users:edit'),
    canEditRoles: isSuperAdmin || permissions.includes('/roles:edit'),
    canEditCategories: isSuperAdmin || permissions.includes('/meeting-categories:edit'),
    canEditSystemConfig: isSuperAdmin || permissions.includes('/system/config:edit'),
    canEditMeetings: isSuperAdmin || permissions.includes('/meetings:edit'),
    canEditFeedback: isSuperAdmin || permissions.includes('/meetings/feedback:edit'),
    canFlowFeedback: isSuperAdmin || permissions.includes('/meetings/feedback:flow'),
  };
}
