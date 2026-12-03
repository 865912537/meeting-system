import { useEffect, useState } from 'react';
import { Button } from '@/components/base/buttons/button';
import { Input } from '@/components/base/input/input';
import { toast } from '@/components/base/toast/toast';
import { configApi } from '@/api/organization';
import { usePermission } from '@/hooks/usePermission';

const FIELD_LABELS: Record<string, string> = {
  system_name: '系统名称',
  meeting_types: '会议类型',
  build_attributes: '建设属性',
  road_grades: '道路等级',
  feedback_methods: '反馈方式',
  max_attachment_size_mb: '附件大小上限（MB）',
  max_attachment_count: '单对象附件数量上限',
  token_expire_minutes: '令牌有效期（分钟）',
};

export default function SystemConfigPage() {
  const [values, setValues] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const { canEditSystemConfig } = usePermission();

  useEffect(() => {
    configApi.get().then((data: Record<string, unknown>) => {
      const next: Record<string, string> = {};
      Object.keys(FIELD_LABELS).forEach((key) => {
        next[key] = data[key] == null ? '' : String(data[key]);
      });
      setValues(next);
    });
  }, []);

  const submit = async () => {
    setLoading(true);
    try {
      await configApi.update(values);
      toast.success('系统配置保存成功');
    } finally {
      setLoading(false);
    }
  };

  const disabled = !canEditSystemConfig;

  return (
    <div className="page-card" style={{ maxWidth: 860 }}>
      <div className="section-title">系统配置</div>
      <div className="config-card">
        {Object.entries(FIELD_LABELS).map(([key, label]) => (
          <div className="config-field" key={key}>
            <label htmlFor={`cfg-${key}`}>{label}</label>
            <Input
              id={`cfg-${key}`}
              value={values[key] ?? ''}
              onChange={(value) => setValues((prev) => ({ ...prev, [key]: value }))}
              isDisabled={disabled}
            />
          </div>
        ))}
        <div className="config-actions">
          <Button variant="primary" onClick={submit} disabled={disabled || loading}>
            {loading ? '保存中…' : '保存配置'}
          </Button>
          {disabled && <span className="text-secondary">需要勾选「系统配置编辑」权限才可修改</span>}
        </div>
      </div>
    </div>
  );
}
