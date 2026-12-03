import { useState } from 'react';
import { Button } from '@/components/base/buttons/button';
import { Input } from '@/components/base/input/input';
import { Chip } from '@/components/base/badges/chip';
import { toast } from '@/components/base/toast/toast';
import { authApi } from '@/api/auth';
import { usePermission } from '@/hooks/usePermission';

export default function ProfilePage() {
  const { user, roles, roleCodes, isSuperAdmin } = usePermission();
  const [oldPassword, setOldPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [saving, setSaving] = useState(false);

  const reset = () => {
    setOldPassword('');
    setNewPassword('');
    setConfirmPassword('');
  };

  const changePassword = async () => {
    if (!oldPassword) { toast.error('请输入原密码'); return; }
    if (newPassword.length < 6) { toast.error('新密码至少 6 位'); return; }
    if (newPassword !== confirmPassword) { toast.error('两次输入的新密码不一致'); return; }
    setSaving(true);
    try {
      await authApi.changePassword(oldPassword, newPassword);
      toast.success('密码修改成功');
      reset();
    } finally {
      setSaving(false);
    }
  };

  const info: Array<[string, React.ReactNode]> = [
    ['用户名', <span key="u">{user?.username}{isSuperAdmin && <Chip color="yellow" variant="caption">内置超级管理员</Chip>}</span>],
    ['真实姓名', user?.real_name ?? '-'],
    ['所属部门', user?.department?.name ?? '-'],
    ['部门层级', user?.department?.level ? `L${user.department.level}` : '-'],
    ['联系电话', user?.phone ?? '-'],
    ['账号状态', <Chip key="s" color="lime" variant="caption">启用</Chip>],
  ];

  return (
    <div className="page-card" style={{ maxWidth: 900 }}>
      <div className="section-title">个人中心</div>
      <div className="native-card" style={{ marginBottom: 20 }}>
        <div className="native-card-title">基本信息</div>
        <div className="profile-info-grid">
          {info.map(([label, value]) => (
            <div className="profile-info-item" key={label}>
              <span className="profile-info-label">{label}</span>
              <span className="profile-info-value">{value}</span>
            </div>
          ))}
          <div className="profile-info-item profile-info-full">
            <span className="profile-info-label">角色</span>
            <span className="profile-info-value profile-tags">
              {roles.map((role) => <Chip key={role.id} color="blue" variant="caption">{role.name}</Chip>)}
            </span>
          </div>
          <div className="profile-info-item profile-info-full">
            <span className="profile-info-label">角色编码</span>
            <span className="profile-info-value profile-tags">
              {roleCodes.map((code) => <Chip key={code} variant="caption">{code}</Chip>)}
            </span>
          </div>
        </div>
      </div>
      <div className="native-card">
        <div className="native-card-title">修改密码</div>
        <div className="profile-pwd-form">
          <div className="profile-field">
            <label>原密码</label>
            <Input type="password" value={oldPassword} onChange={setOldPassword} placeholder="请输入原密码" aria-label="原密码" />
          </div>
          <div className="profile-field">
            <label>新密码</label>
            <Input type="password" value={newPassword} onChange={setNewPassword} placeholder="至少 6 位" aria-label="新密码" />
          </div>
          <div className="profile-field">
            <label>确认新密码</label>
            <Input type="password" value={confirmPassword} onChange={setConfirmPassword} placeholder="请再次输入新密码" aria-label="确认新密码" />
          </div>
          <div className="profile-actions">
            <Button variant="primary" onClick={changePassword} disabled={saving}>{saving ? '保存中…' : '保存修改'}</Button>
            <Button variant="secondary" onClick={reset}>重置</Button>
          </div>
        </div>
      </div>
    </div>
  );
}
