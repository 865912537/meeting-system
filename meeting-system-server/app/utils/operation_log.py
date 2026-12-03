"""操作日志写入工具（由业务路由显式调用，保证资源 ID 准确）。"""
import json
import time
from fastapi import Request
from sqlalchemy.orm import Session

from app.models import OperationLog, User


def log_operation(
    db: Session,
    user: User,
    request: Request | None,
    module: str,
    action: str,
    resource_type: str | None = None,
    resource_id: int | None = None,
    resource_name: str | None = None,
    params: dict | None = None,
    status: str = "success",
    error_message: str | None = None,
    duration_ms: int = 0,
    commit: bool = True,
) -> None:
    dept = user.department
    role = user.role
    entry = OperationLog(
        user_id=user.id,
        username=user.username,
        real_name=user.real_name,
        department_id=dept.id if dept else None,
        department_name=dept.name if dept else None,
        role_id=role.id if role else None,
        role_name=role.name if role else None,
        module=module,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        resource_name=resource_name,
        request_method=request.method if request else None,
        request_path=str(request.url.path) if request else None,
        request_params=json.dumps(params, ensure_ascii=False, default=str) if params else None,
        response_code=200 if status == "success" else 400,
        ip_address=request.client.host if request and request.client else None,
        user_agent=request.headers.get("user-agent")[:500] if request else None,
        status=status,
        error_message=error_message,
        duration=int(duration_ms or 0),
    )
    db.add(entry)
    if commit:
        db.commit()


def parse_module(path: str) -> str:
    mapping = {
        "auth": "认证", "meetings": "会议管理", "users": "用户管理",
        "roles": "角色管理", "departments": "部门管理", "meeting-categories": "会议类别",
        "operation-logs": "系统设置", "attachments": "附件管理",
    }
    for key, value in mapping.items():
        if f"/{key}" in path:
            return value
    return "会议管理"


def parse_action(method: str) -> str:
    return {"POST": "新增", "PUT": "修改", "DELETE": "删除", "GET": "查看"}.get(method, "查看")
