import React, { useMemo, useState } from 'react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import { Layout, Menu } from '@/ui';
import {
  CalendarOutlined, PlusCircleOutlined, CopyOutlined, TeamOutlined, SettingOutlined,
  MenuFoldOutlined, MenuUnfoldOutlined, BellOutlined, FullscreenOutlined, LogoutOutlined,
  UserOutlined, KeyOutlined, HomeOutlined,
} from '@ant-design/icons';
import type { MenuProps } from '@/ui';
import { usePermission } from '@/hooks/usePermission';
import { useAppDispatch } from '@/store/hooks';
import { clearAuth } from '@/store/slices/authSlice';
import { authApi } from '@/api/auth';
import { Button } from '@/components/base/buttons/button';
import { Avatar } from '@/components/base/avatar/avatar';
import { Breadcrumb, BreadcrumbItem } from '@/components/base/breadcrumb/breadcrumb';
import { Drawer, DrawerBody, DrawerFooter, DrawerHeader } from '@/components/base/drawer/drawer';
import { Input } from '@/components/base/input/input';
import { Chip } from '@/components/base/badges/chip';
import { toast } from '@/components/base/toast/toast';
import MeetingCalendar from '@/components/MeetingCalendar';
import NotificationPanel from '@/components/NotificationPanel';

const { Sider, Header, Content, Footer } = Layout;

type AppMenuItem = {
  key: string;
  icon?: React.ReactNode;
  label: React.ReactNode;
  permission?: string;
  children?: AppMenuItem[];
  type?: 'divider';
};

const ALL_MENU: AppMenuItem[] = [
  { key: '/', icon: <CalendarOutlined />, label: '会议管理', permission: '' },
  { key: '/meetings/create', icon: <PlusCircleOutlined />, label: '发起会议', permission: '/meetings/create' },
  { key: '/meetings/supplement', icon: <CopyOutlined />, label: '会议补录', permission: '/meetings/supplement' },
  {
    key: 'org', icon: <TeamOutlined />, label: '组织管理', permission: '/departments',
    children: [
      { key: '/departments', label: '部门管理', permission: '/departments' },
      { key: '/users', label: '用户管理', permission: '/users' },
      { key: '/roles', label: '角色管理', permission: '/roles' },
      { key: '/meeting-categories', label: '会议类别', permission: '/meeting-categories' },
    ],
  },
  {
    key: 'system', icon: <SettingOutlined />, label: '系统设置', permission: '/system/logs',
    children: [
      { key: '/system/logs', label: '操作日志', permission: '/system/logs' },
      { key: '/system/config', label: '系统配置', permission: '/system/config' },
    ],
  },
];

function filterMenu(items: AppMenuItem[], has: (code: string) => boolean): AppMenuItem[] {
  return items.flatMap((item) => {
    if (item.permission && !has(item.permission)) return [];
    if (item.children) {
      const children = filterMenu(item.children, has);
      if (!children.length) return [];
      return [{ ...item, children }];
    }
    return [item];
  });
}

type BreadcrumbCrumb = { title: string; path: string; color: 'blue' | 'lime' | 'pink' | 'neutral' };

export default function MainLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const [drawer, setDrawer] = useState<'profile' | 'password' | 'calendar' | 'notifications' | null>(null);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const dispatch = useAppDispatch();
  const { user, roles, roleCodes, isSuperAdmin, hasPermission } = usePermission();

  const menuItems = useMemo(() => filterMenu(ALL_MENU, hasPermission), [hasPermission]);

  const crumbs = useMemo(() => {
    const segments = location.pathname.split('/').filter(Boolean);
    const names: Record<string, string> = {
      meetings: '会议管理', create: '发起会议', supplement: '会议补录',
      edit: '编辑会议', feedback: '会议反馈', departments: '部门管理',
      users: '用户管理', roles: '角色管理', 'meeting-categories': '会议类别',
      system: '系统设置', logs: '操作日志', config: '系统配置', profile: '个人中心',
    };
    const colors: Array<'blue' | 'lime' | 'pink' | 'neutral'> = ['blue', 'lime', 'pink', 'neutral'];
    const list: BreadcrumbCrumb[] = [];
    let acc = '';
    segments.forEach((s, i) => {
      acc += `/${s}`;
      list.push({ title: names[s] ?? s, path: acc, color: colors[(i + 1) % colors.length] });
    });
    return list;
  }, [location.pathname]);

  const doLogout = async () => {
    setUserMenuOpen(false);
    try { await authApi.logout(); } catch { /* 登出失败也清理本地状态 */ }
    dispatch(clearAuth());
    navigate('/login', { replace: true });
  };

  const openDrawer = (kind: 'profile' | 'password' | 'calendar' | 'notifications') => {
    setUserMenuOpen(false);
    setDrawer(kind);
  };

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider
        width={180}
        collapsedWidth={64}
        collapsible
        collapsed={collapsed}
        trigger={null}
        theme="dark"
        style={{ position: 'fixed', left: 0, top: 0, bottom: 0, zIndex: 10 }}
      >
        <div className="ant-layout-sider-logo">
          <img className="sider-emblem" src="/guohui.png" alt="中华人民共和国国徽" />
          {!collapsed && <span>会议系统</span>}
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[location.pathname]}
          defaultOpenKeys={location.pathname.startsWith('/system') ? ['system'] :
            ['/departments', '/users', '/roles', '/meeting-categories'].includes(location.pathname) ? ['org'] : []}
          items={menuItems as MenuProps['items']}
          onClick={({ key }) => navigate(key)}
          style={{ background: 'transparent', borderInlineEnd: 'none' }}
        />
      </Sider>
      <Layout style={{ marginLeft: collapsed ? 64 : 180, minHeight: '100vh' }}>
        <Header className="ant-layout-header-custom" style={{ position: 'sticky', top: 0, zIndex: 9, padding: '0 20' }}>
          <div className="header-left">
            <Button size="small" variant="ghost" aria-label={collapsed ? '展开菜单' : '收起菜单'}
              onClick={() => setCollapsed(!collapsed)}>
              {collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
            </Button>
            <Breadcrumb aria-label="面包屑导航" className="app-breadcrumb">
              <BreadcrumbItem icon={HomeOutlined} onClick={() => navigate('/')}>首页</BreadcrumbItem>
              {crumbs.map((c, i) => (
                <BreadcrumbItem key={c.path} current={i === crumbs.length - 1} onClick={() => navigate(c.path)}>
                  <span className="crumb-with-avatar">
                    <Avatar size="xs" color={c.color} initials={c.title.slice(0, 1)} />
                    <span>{c.title}</span>
                  </span>
                </BreadcrumbItem>
              ))}
            </Breadcrumb>
          </div>
          <div className="right-toolbar">
            <Button size="small" variant="ghost" aria-label="会议日历" title="会议日历"
              leadingIcon={CalendarOutlined as any} onClick={() => setDrawer('calendar')} />
            <button className="toolbar-bell" title="通知" aria-label="通知" onClick={() => setDrawer('notifications')}>
              <BellOutlined />
            </button>
            <span className="toolbar-bell" title="全屏" onClick={() => {
              if (!document.fullscreenElement) document.documentElement.requestFullscreen();
              else document.exitFullscreen();
            }}><FullscreenOutlined /></span>
            <div className="user-menu-wrap">
              <button className="user-menu-trigger" onClick={() => setUserMenuOpen((v) => !v)} aria-expanded={userMenuOpen}>
                <Avatar size="sm" color="blue" initials={(user?.real_name ?? '用').slice(0, 1)} />
                <span className="user-menu-name">{user?.real_name ?? '用户'}</span>
                <span className="user-menu-caret">▾</span>
              </button>
              {userMenuOpen && (
                <div className="user-menu-panel" role="menu">
                  <button role="menuitem" onClick={() => openDrawer('profile')}><UserOutlined />个人中心</button>
                  <button role="menuitem" onClick={() => openDrawer('password')}><KeyOutlined />修改密码</button>
                  <div className="user-menu-divider" />
                  <button role="menuitem" onClick={() => void doLogout()}><LogoutOutlined />退出登录</button>
                </div>
              )}
            </div>
          </div>
        </Header>
        <Content style={{ background: '#f5f7fa' }}>
          <div className="page-container"><Outlet /></div>
        </Content>
        <Footer className="footer-copy">© 2026 道路审查会议管理系统</Footer>
      </Layout>

      {/* 会议日历抽屉 */}
      <Drawer isOpen={drawer === 'calendar'} onOpenChange={(v) => { if (!v) setDrawer(null); }} placement="end" size="lg"
        className="calendar-drawer" aria-label="会议日历">
        <DrawerHeader title="会议日历" description="按月查看我发起的会议，点击日期或标签查看会议详情" />
        <DrawerBody>
          <MeetingCalendar onClose={() => setDrawer(null)} />
        </DrawerBody>
      </Drawer>

      {/* 通知抽屉 */}
      <Drawer isOpen={drawer === 'notifications'} onOpenChange={(v) => { if (!v) setDrawer(null); }} placement="end" size="md"
        className="notification-drawer" aria-label="通知">
        <DrawerHeader title="通知" description="与我相关的会议动态" />
        <DrawerBody>
          <NotificationPanel onClose={() => setDrawer(null)} />
        </DrawerBody>
      </Drawer>

      {/* 个人中心抽屉 */}
      <Drawer isOpen={drawer === 'profile'} onOpenChange={(v) => { if (!v) setDrawer(null); }} placement="end" size="md" aria-label="个人中心">
        <DrawerHeader title="个人中心" description="查看当前账号的基本信息与角色" />
        <DrawerBody>
          <div className="drawer-profile">
            <div className="drawer-profile-head">
              <Avatar size="lg" color="blue" initials={(user?.real_name ?? '用').slice(0, 1)} />
              <div>
                <div className="drawer-profile-name">{user?.real_name ?? '用户'}</div>
                <div className="drawer-profile-sub">@{user?.username}</div>
              </div>
            </div>
            <div className="drawer-info-grid">
              <div><span>用户名</span><b>{user?.username ?? '-'}{isSuperAdmin && <Chip color="yellow" variant="caption">超管</Chip>}</b></div>
              <div><span>真实姓名</span><b>{user?.real_name ?? '-'}</b></div>
              <div><span>所属部门</span><b>{user?.department?.name ?? '-'}</b></div>
              <div><span>部门层级</span><b>{user?.department?.level ? `L${user.department.level}` : '-'}</b></div>
              <div><span>联系电话</span><b>{user?.phone ?? '-'}</b></div>
              <div><span>账号状态</span><b><Chip color="lime" variant="caption">启用</Chip></b></div>
            </div>
            <div className="drawer-info-block">
              <span className="drawer-info-label">角色</span>
              <div className="profile-tags">{roles.map((r) => <Chip key={r.id} color="blue" variant="caption">{r.name}</Chip>)}</div>
            </div>
            <div className="drawer-info-block">
              <span className="drawer-info-label">角色编码</span>
              <div className="profile-tags">{roleCodes.map((code) => <Chip key={code} variant="caption">{code}</Chip>)}</div>
            </div>
          </div>
        </DrawerBody>
        <DrawerFooter>
          <Button variant="primary" onClick={() => openDrawer('password')}>修改密码</Button>
          <Button variant="secondary" onClick={() => setDrawer(null)}>关闭</Button>
        </DrawerFooter>
      </Drawer>

      {/* 修改密码抽屉 */}
      <PasswordDrawer open={drawer === 'password'} onClose={() => setDrawer(null)} />
    </Layout>
  );
}

function PasswordDrawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [oldPassword, setOldPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [saving, setSaving] = useState(false);

  const reset = () => { setOldPassword(''); setNewPassword(''); setConfirmPassword(''); };
  const changePassword = async () => {
    if (!oldPassword) { toast.error('请输入原密码'); return; }
    if (newPassword.length < 6) { toast.error('新密码至少 6 位'); return; }
    if (newPassword !== confirmPassword) { toast.error('两次输入的新密码不一致'); return; }
    setSaving(true);
    try {
      await authApi.changePassword(oldPassword, newPassword);
      toast.success('密码修改成功');
      reset();
      onClose();
    } finally { setSaving(false); }
  };

  return (
    <Drawer isOpen={open} onOpenChange={(v) => { if (!v) onClose(); }} placement="end" size="sm" aria-label="修改密码">
      <DrawerHeader title="修改密码" description="修改后将使用新密码登录" />
      <DrawerBody>
        <div className="drawer-pwd-form">
          <div className="native-field"><label className="native-field-label">原密码</label>
            <Input type="password" value={oldPassword} onChange={setOldPassword} placeholder="请输入原密码" aria-label="原密码" /></div>
          <div className="native-field"><label className="native-field-label">新密码</label>
            <Input type="password" value={newPassword} onChange={setNewPassword} placeholder="至少 6 位" aria-label="新密码" /></div>
          <div className="native-field"><label className="native-field-label">确认新密码</label>
            <Input type="password" value={confirmPassword} onChange={setConfirmPassword} placeholder="请再次输入新密码" aria-label="确认新密码" /></div>
        </div>
      </DrawerBody>
      <DrawerFooter>
        <Button variant="primary" onClick={() => void changePassword()} disabled={saving}>{saving ? '保存中…' : '保存修改'}</Button>
        <Button variant="secondary" onClick={() => { reset(); onClose(); }}>取消</Button>
      </DrawerFooter>
    </Drawer>
  );
}
