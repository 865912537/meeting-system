import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { LockOutlined, UserOutlined } from '@ant-design/icons';
import { Button } from '@/components/base/buttons/button';
import { Input } from '@/components/base/input/input';
import { Checkbox } from '@/components/base/checkbox/checkbox';
import { toast } from '@/components/base/toast/toast';
import { authApi } from '@/api/auth';
import { useAppDispatch } from '@/store/hooks';
import { setAuth } from '@/store/slices/authSlice';

export default function LoginPage() {
  const [username, setUsername] = useState(localStorage.getItem('meeting_remember_user') || '');
  const [password, setPassword] = useState('');
  const [remember, setRemember] = useState(!!localStorage.getItem('meeting_remember_user'));
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const navigate = useNavigate();
  const dispatch = useAppDispatch();

  const onLogin = async () => {
    if (!username.trim()) { setError('请输入用户名'); return; }
    if (!password) { setError('请输入密码'); return; }
    setError('');
    setLoading(true);
    try {
      const result = await authApi.login(username, password);
      dispatch(setAuth({ token: result.access_token, user: result.user }));
      if (remember) localStorage.setItem('meeting_remember_user', username);
      else localStorage.removeItem('meeting_remember_user');
      toast.success('登录成功');
      navigate('/', { replace: true });
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || '登录失败，请检查用户名和密码');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="login-header">
          <img className="login-emblem" src="/guohui.png" alt="中华人民共和国国徽" />
          <div className="login-title">道路审查会议管理系统</div>
          <div className="login-subtitle">MEETING MANAGEMENT SYSTEM</div>
        </div>
        <div className="login-divider" />
        <div className="login-form">
          <div className="login-field">
            <Input
              value={username}
              onChange={setUsername}
              placeholder="用户名"
              leadingIcon={UserOutlined as any}
              onKeyDown={(e: any) => { if (e.key === 'Enter') onLogin(); }}
              aria-label="用户名"
            />
          </div>
          <div className="login-field">
            <Input
              value={password}
              onChange={setPassword}
              placeholder="密码"
              type="password"
              leadingIcon={LockOutlined as any}
              onKeyDown={(e: any) => { if (e.key === 'Enter') onLogin(); }}
              aria-label="密码"
            />
          </div>
          {error ? <div className="login-error">{error}</div> : null}
          <div className="login-remember">
            <Checkbox isSelected={remember} onChange={setRemember}>记住用户名</Checkbox>
          </div>
          <Button
            variant="primary"
            className="login-submit-btn"
            disabled={loading}
            onClick={onLogin}
          >
            {loading ? '登录中…' : '登 录'}
          </Button>
        </div>
      </div>
    </div>
  );
}
