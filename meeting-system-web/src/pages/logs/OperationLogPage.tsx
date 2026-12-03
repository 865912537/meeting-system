import { useCallback, useEffect, useState } from 'react';
import { Button } from '@/components/base/buttons/button';
import { Input } from '@/components/base/input/input';
import { Select, SelectItem } from '@/components/base/select/select';
import {
  Table, TableHeader, TableColumn, TableBody, TableRow, TableCell,
} from '@/components/base/table/table';
import { Chip } from '@/components/base/badges/chip';
import { toast } from '@/components/base/toast/toast';
import { DownloadOutlined } from '@ant-design/icons';
import { logApi } from '@/api/opinions';
import DateTimePicker from '@/components/DateTimePicker';
import { formatDateTime } from '@/utils/format';

const MODULES = ['认证', '会议管理', '用户管理', '角色管理', '部门管理', '会议类别', '系统设置', '意见管理', '附件管理'];
const ACTIONS = ['登录', '登出', '新增', '修改', '删除', '查看', '提交', '退回', '锁定', '签收'];

export default function OperationLogPage() {
  const [items, setItems] = useState<any[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [keyword, setKeyword] = useState('');
  const [module, setModule] = useState<string>();
  const [action, setAction] = useState<string>();
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [stats, setStats] = useState<any>(null);

  const load = useCallback(async () => {
    const result = await logApi.list({
      page, page_size: 20,
      ...(keyword ? { username: keyword } : {}),
      ...(module ? { module } : {}),
      ...(action ? { action } : {}),
      ...(startDate ? { start_date: startDate } : {}),
      ...(endDate ? { end_date: endDate } : {}),
    });
    setItems(result.items);
    setTotal(result.total);
  }, [page, keyword, module, action, startDate, endDate]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { logApi.statistics({}).then(setStats); }, []);

  const totalPages = Math.max(1, Math.ceil(total / 20));
  const statCards = [
    { title: '操作总数', value: stats?.total_operations ?? 0 },
    { title: '成功次数', value: stats?.success_count ?? 0, tone: 'good' },
    { title: '失败次数', value: stats?.failed_count ?? 0, tone: 'bad' },
    { title: '平均耗时(ms)', value: stats?.avg_duration ?? 0 },
  ];

  return (
    <div className="page-card">
      <div className="section-title">操作日志</div>
      <div className="stat-grid">
        {statCards.map((card) => (
          <div className="native-card stat-card" key={card.title}>
            <div className="stat-title">{card.title}</div>
            <div className={`stat-value ${card.tone === 'good' ? 'stat-good' : card.tone === 'bad' ? 'stat-bad' : ''}`}>{card.value}</div>
          </div>
        ))}
      </div>
      <div className="toolbar">
        <Input
          value={keyword}
          onChange={setKeyword}
          placeholder="搜索操作用户"
          aria-label="搜索操作用户"
          className="log-search"
          onKeyDown={(e: any) => { if (e.key === 'Enter') { setPage(1); load(); } }}
        />
        <Select
          aria-label="操作模块"
          placeholder="操作模块"
          className="log-select-module"
          selectedKey={module ?? null}
          onSelectionChange={(key) => { setModule(key == null ? undefined : String(key)); setPage(1); }}
        >
          {MODULES.map((v) => <SelectItem key={v} id={v}>{v}</SelectItem>)}
        </Select>
        <Select
          aria-label="操作类型"
          placeholder="操作类型"
          className="log-select-action"
          selectedKey={action ?? null}
          onSelectionChange={(key) => { setAction(key == null ? undefined : String(key)); setPage(1); }}
        >
          {ACTIONS.map((v) => <SelectItem key={v} id={v}>{v}</SelectItem>)}
        </Select>
        <div className="date-range">
          <DateTimePicker value={startDate} onChange={setStartDate} ariaLabel="开始日期" placeholder="开始日期" />
          <span>至</span>
          <DateTimePicker value={endDate} onChange={setEndDate} ariaLabel="结束日期" placeholder="结束日期" />
        </div>
        <Button variant="primary" onClick={() => { setPage(1); load(); }}>查询</Button>
        <Button
          variant="secondary"
          leadingIcon={DownloadOutlined as any}
          onClick={() => { toast.info('开始导出 CSV 文件'); logApi.export('csv'); }}
        >导出</Button>
      </div>
      <div className="native-table-wrap">
        <Table aria-label="操作日志" size="sm">
          <TableHeader>
            <TableColumn isRowHeader>操作时间</TableColumn>
            <TableColumn>操作用户</TableColumn>
            <TableColumn>所属部门</TableColumn>
            <TableColumn>操作模块</TableColumn>
            <TableColumn>操作类型</TableColumn>
            <TableColumn>资源名称</TableColumn>
            <TableColumn>状态</TableColumn>
            <TableColumn>耗时</TableColumn>
          </TableHeader>
          <TableBody>
            {items.map((row) => (
              <TableRow key={row.id}>
                <TableCell>{formatDateTime(row.created_at)}</TableCell>
                <TableCell>{row.real_name}</TableCell>
                <TableCell>{row.department_name}</TableCell>
                <TableCell>{row.module}</TableCell>
                <TableCell>{row.action}</TableCell>
                <TableCell>{row.resource_name}</TableCell>
                <TableCell>
                  <Chip color={row.status === 'success' ? 'lime' : 'rose'} variant="caption">
                    {row.status === 'success' ? '成功' : '失败'}
                  </Chip>
                </TableCell>
                <TableCell>{row.duration ?? 0}ms</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <div className="native-pager">
        <Button variant="secondary" size="small" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>上一页</Button>
        <span>{page} / {totalPages}　共 {total} 条</span>
        <Button variant="secondary" size="small" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>下一页</Button>
      </div>
    </div>
  );
}
