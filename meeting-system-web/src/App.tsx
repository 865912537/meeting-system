import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { App as AntdApp, Result } from '@/ui';
import MainLayout from '@/components/layout/MainLayout';
import { usePermission } from '@/hooks/usePermission';
import LoginPage from '@/pages/login/LoginPage';
import MeetingListPage from '@/pages/home/MeetingListPage';
import MeetingFormPage from '@/pages/meetings/MeetingFormPage';
import MeetingFeedbackPage from '@/pages/meetings/MeetingFeedbackPage';
import DepartmentPage from '@/pages/departments/DepartmentPage';
import UserListPage from '@/pages/users/UserListPage';
import RoleListPage from '@/pages/roles/RoleListPage';
import CategoryPage from '@/pages/categories/CategoryPage';
import OperationLogPage from '@/pages/logs/OperationLogPage';
import SystemConfigPage from '@/pages/system/SystemConfigPage';
import ProfilePage from '@/pages/profile/ProfilePage';

function RequireAuth({ children, permission }: { children: React.ReactNode; permission?: string }) {
  const { isLoggedIn, hasPermission } = usePermission();
  const location = useLocation();
  if (!isLoggedIn) return <Navigate to="/login" state={{ from: location }} replace />;
  if (permission && !hasPermission(permission)) {
    return <Result status="403" title="403" subTitle="抱歉，您没有访问该页面的权限" />;
  }
  return <>{children}</>;
}

export default function App() {
  return (
    <AntdApp>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            element={<RequireAuth><MainLayout /></RequireAuth>}
          >
            <Route index element={<MeetingListPage />} />
            <Route path="meetings/create" element={<RequireAuth permission="/meetings/create"><MeetingFormPage key="create" mode="create" /></RequireAuth>} />
            <Route path="meetings/supplement" element={<RequireAuth permission="/meetings/supplement"><MeetingFormPage key="supplement" mode="supplement" /></RequireAuth>} />
            <Route path="meetings/:id/edit" element={<RequireAuth permission="/meetings:edit"><MeetingFormPage key="edit" mode="edit" /></RequireAuth>} />
            <Route path="meetings/:id/feedback" element={<MeetingFeedbackPage />} />
            <Route path="departments" element={<RequireAuth permission="/departments"><DepartmentPage /></RequireAuth>} />
            <Route path="users" element={<RequireAuth permission="/users"><UserListPage /></RequireAuth>} />
            <Route path="roles" element={<RequireAuth permission="/roles"><RoleListPage /></RequireAuth>} />
            <Route path="meeting-categories" element={<RequireAuth permission="/meeting-categories"><CategoryPage /></RequireAuth>} />
            <Route path="system/logs" element={<RequireAuth permission="/system/logs"><OperationLogPage /></RequireAuth>} />
            <Route path="system/config" element={<RequireAuth permission="/system/config"><SystemConfigPage /></RequireAuth>} />
            <Route path="profile" element={<ProfilePage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AntdApp>
  );
}
