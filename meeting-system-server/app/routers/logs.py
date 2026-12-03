"""操作日志接口：列表、详情、统计、导出。"""
import csv
import io
from collections import Counter
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import OperationLog, User
from app.schemas.common import serialize
from app.utils.deps import require_roles
from app.utils.errors import NotFoundError
from app.utils.response import ok, paginated

router = APIRouter(prefix="/operation-logs", tags=["操作日志"])

LOG_FIELDS = [
    "id", "username", "real_name", "department_name", "role_name", "module", "action",
    "resource_type", "resource_id", "resource_name", "request_method", "request_path",
    "ip_address", "status", "duration", "created_at",
]


def _filtered(db, user_id, username, module, action, status, start_date, end_date, ip_address):
    query = db.query(OperationLog)
    if user_id:
        query = query.filter(OperationLog.user_id == user_id)
    if username:
        query = query.filter(OperationLog.real_name.contains(username) | OperationLog.username.contains(username))
    if module:
        query = query.filter(OperationLog.module == module)
    if action:
        query = query.filter(OperationLog.action == action)
    if status:
        query = query.filter(OperationLog.status == status)
    if ip_address:
        query = query.filter(OperationLog.ip_address.contains(ip_address))
    if start_date:
        try:
            query = query.filter(OperationLog.created_at >= datetime.fromisoformat(start_date))
        except ValueError:
            pass
    if end_date:
        try:
            # 兼容 date-only（补到当天 23:59:59）与带时分的 datetime-local 值
            end = datetime.fromisoformat(end_date)
            if "T" not in end_date:
                end = end.replace(hour=23, minute=59, second=59)
            query = query.filter(OperationLog.created_at <= end)
        except ValueError:
            pass
    return query


@router.get("")
def list_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user_id: int | None = None,
    username: str | None = None,
    module: str | None = None,
    action: str | None = None,
    status: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    ip_address: str | None = None,
    _: User = Depends(require_roles("system_admin", "admin")),
    db: Session = Depends(get_db),
):
    query = _filtered(db, user_id, username, module, action, status, start_date, end_date, ip_address)
    total = query.count()
    rows = query.order_by(OperationLog.created_at.desc(), OperationLog.id.desc()) \
        .offset((page - 1) * page_size).limit(page_size).all()
    return paginated([serialize(r, LOG_FIELDS) for r in rows], total, page, page_size)


@router.get("/statistics")
def statistics(
    start_date: str | None = None,
    end_date: str | None = None,
    _: User = Depends(require_roles("system_admin", "admin")),
    db: Session = Depends(get_db),
):
    query = _filtered(db, None, None, None, None, None, start_date, end_date, None)
    rows = query.all()
    total = len(rows)
    success = sum(1 for r in rows if r.status == "success")
    avg = int(sum(r.duration or 0 for r in rows) / total) if total else 0
    modules = Counter(r.module for r in rows)
    users = Counter(r.real_name for r in rows)
    days = Counter(r.created_at.strftime("%Y-%m-%d") if r.created_at else "-" for r in rows)
    return ok({
        "total_operations": total,
        "success_count": success,
        "failed_count": total - success,
        "avg_duration": avg,
        "modules": [{"module": k, "count": v, "percentage": round(v * 100 / total, 1) if total else 0}
                    for k, v in modules.most_common()],
        "top_users": [{"user": k, "count": v} for k, v in users.most_common(5)],
        "daily_trend": [{"date": k, "count": v} for k, v in sorted(days.items())],
    })


@router.get("/export")
def export_logs(
    format: str = Query("csv"),
    start_date: str | None = None,
    end_date: str | None = None,
    _: User = Depends(require_roles("system_admin")),
    db: Session = Depends(get_db),
):
    rows = _filtered(db, None, None, None, None, None, start_date, end_date, None) \
        .order_by(OperationLog.created_at.desc()).all()
    if format == "xlsx":
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "操作日志"
        headers = ["操作时间", "操作用户", "所属部门", "模块", "操作", "资源名称", "状态", "耗时(ms)"]
        ws.append(headers)
        for r in rows:
            ws.append([r.created_at.isoformat() if r.created_at else "", r.real_name,
                       r.department_name, r.module, r.action, r.resource_name, r.status, r.duration])
        buffer = io.BytesIO()
        wb.save(buffer)
        buffer.seek(0)
        return StreamingResponse(
            buffer,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="operation_logs.xlsx"'},
        )
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["操作时间", "操作用户", "所属部门", "模块", "操作", "资源名称", "状态", "耗时(ms)"])
    for r in rows:
        writer.writerow([r.created_at.isoformat() if r.created_at else "", r.real_name,
                         r.department_name, r.module, r.action, r.resource_name, r.status, r.duration])
    return StreamingResponse(
        iter([output.getvalue()]), media_type="text/csv; charset=utf-8-sig",
        headers={"Content-Disposition": 'attachment; filename="operation_logs.csv"'},
    )


@router.get("/{log_id}")
def get_log(
    log_id: int,
    _: User = Depends(require_roles("system_admin", "admin")),
    db: Session = Depends(get_db),
):
    row = db.query(OperationLog).filter(OperationLog.id == log_id).first()
    if not row:
        raise NotFoundError("日志不存在")
    return ok(serialize(row))
