"""会议接口。"""
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas.meeting import LeaderHandover, MeetingCreate, MeetingUpdate, StatusUpdate
from app.services import meeting_service
from app.utils.deps import get_current_user, require_permission
from app.utils.operation_log import log_operation
from app.utils.response import ok, paginated

router = APIRouter(prefix="/meetings", tags=["会议管理"])


@router.get("")
def list_meetings(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    category: str | None = None,
    category_id: int | None = None,
    status: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    keyword: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = meeting_service.MeetingService(db).list_meetings(
        user, page, page_size, category, category_id,
        status, start_date, end_date, keyword,
    )
    return paginated(data["items"], data["total"], page, page_size)


@router.post("")
def create_meeting(
    data: MeetingCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = meeting_service.MeetingService(db).create_meeting(user, data, is_supplement=False)
    log_operation(db, user, request, "会议管理", "新增", "meeting", result["id"], result["title"])
    return ok(result, "会议发起成功", 201)


@router.post("/supplement")
def supplement_meeting(
    data: MeetingCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = meeting_service.MeetingService(db).create_meeting(user, data, is_supplement=True)
    log_operation(db, user, request, "会议管理", "补录", "meeting", result["id"], result["title"])
    return ok(result, "会议补录成功", 201)


@router.get("/{meeting_id}")
def get_meeting(
    meeting_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ok(meeting_service.MeetingService(db).get_detail(user, meeting_id))


@router.put("/{meeting_id}")
def update_meeting(
    meeting_id: int,
    data: MeetingUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    _perm: User = Depends(require_permission("/meetings:edit")),
    db: Session = Depends(get_db),
):
    result = meeting_service.MeetingService(db).update_meeting(user, meeting_id, data)
    log_operation(db, user, request, "会议管理", "修改", "meeting", meeting_id, result["title"])
    return ok(result, "会议修改成功")


@router.delete("/{meeting_id}")
def delete_meeting(
    meeting_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    _perm: User = Depends(require_permission("/meetings:edit")),
    db: Session = Depends(get_db),
):
    meeting_service.MeetingService(db).delete_meeting(user, meeting_id)
    log_operation(db, user, request, "会议管理", "删除", "meeting", meeting_id)
    return ok(message="会议删除成功")


@router.put("/{meeting_id}/status")
def update_status(
    meeting_id: int,
    data: StatusUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # 状态流转属于会议发起人待办，不要求「会议编辑」权限码；服务层严格校验 creator_id
    result = meeting_service.MeetingService(db).update_status(user, meeting_id, data.status)
    log_operation(db, user, request, "会议管理", "状态变更", "meeting", meeting_id)
    return ok(result, "会议状态更新成功")


@router.post("/{meeting_id}/sign")
def sign_meeting(
    meeting_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """查看会议（详情/反馈/编辑）时自动签收：被指派人/部门首次打开即签收。"""
    return ok(meeting_service.MeetingService(db).sign_meeting(user, meeting_id))


@router.put("/{meeting_id}/transfer-leader")
def transfer_leader(
    meeting_id: int,
    data: LeaderHandover,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # 整体移交属于当前负责人待办，不额外要求权限码；服务层严格校验负责人身份与接收人范围
    result = meeting_service.MeetingService(db).handover_leader(
        user, meeting_id, data.to_user_id, data.reason)
    log_operation(db, user, request, "会议管理", "负责人移交", "meeting", meeting_id)
    return ok(result, "会议负责人已移交")
