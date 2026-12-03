"""会议反馈接口：三类意见 CRUD 与参会人意见流转。"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas.opinion import (
    DeptAssignRequest, FeedbackUnitCreate, FeedbackUnitUpdate, LeaderOpinionCreate,
    LeaderOpinionUpdate, MemberOpinionCreate, MemberOpinionUpdate, ReturnRequest, TransferRequest,
)
from app.services.dept_assignment_service import DeptAssignmentService
from app.services.opinion_service import OpinionService
from app.utils.deps import get_current_user, require_any_permission, require_permission
from app.utils.operation_log import log_operation
from app.utils.response import ok

router = APIRouter(tags=["会议反馈"])


def _log(request, user, db, action, resource_type, resource_id, name=None):
    log_operation(db, user, request, "意见管理", action, resource_type, resource_id, name)


@router.get("/meetings/{meeting_id}/feedback")
def get_feedback(
    meeting_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ok(OpinionService(db).feedback_detail(user, meeting_id))


# ---- 参会部门指派 ----
@router.get("/meetings/{meeting_id}/dept-assignments")
def list_dept_assignments(
    meeting_id: int,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    return ok(DeptAssignmentService(db).dept_assignments(user, meeting_id))


@router.post("/meetings/{meeting_id}/dept-assignments/{assignment_id}/assign")
def assign_dept_participants(
    meeting_id: int, assignment_id: int, data: DeptAssignRequest, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db), _perm: User = Depends(require_permission("/meetings/feedback:edit")),
):
    result = DeptAssignmentService(db).assign(user, meeting_id, assignment_id, data.user_ids)
    _log(request, user, db, "指派参会人员", "meeting_dept_assignment", assignment_id)
    return ok(result, "参会人员指派成功")


# ---- 参会负责人意见 ----
@router.post("/meetings/{meeting_id}/leader-opinions")
def add_leader_opinion(
    meeting_id: int, data: LeaderOpinionCreate, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db), _perm: User = Depends(require_permission("/meetings/feedback:edit")),
):
    result = OpinionService(db).add_leader_opinion(user, meeting_id, data)
    _log(request, user, db, "新增", "leader_opinion", result["id"], result["review_unit"])
    return ok(result, "负责人意见添加成功", 201)


@router.put("/leader-opinions/{opinion_id}")
def update_leader_opinion(
    opinion_id: int, data: LeaderOpinionUpdate, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
    # 转交后的接收人凭流转权即可填写/编辑自己签收的负责人意见
    _perm: User = Depends(require_any_permission("/meetings/feedback:edit", "/meetings/feedback:flow")),
):
    result = OpinionService(db).update_leader_opinion(user, opinion_id, data)
    _log(request, user, db, "修改", "leader_opinion", opinion_id)
    return ok(result, "负责人意见修改成功")


@router.delete("/leader-opinions/{opinion_id}")
def delete_leader_opinion(
    opinion_id: int, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db), _perm: User = Depends(require_permission("/meetings/feedback:edit")),
):
    OpinionService(db).delete_leader_opinion(user, opinion_id)
    _log(request, user, db, "删除", "leader_opinion", opinion_id)
    return ok(message="负责人意见删除成功")


@router.put("/leader-opinions/{opinion_id}/transfer")
def transfer_leader_opinion(
    opinion_id: int, data: TransferRequest, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db), _perm: User = Depends(require_permission("/meetings/feedback:flow")),
):
    result = OpinionService(db).transfer_leader_opinion(user, opinion_id, data.to_user_id, data.reason)
    _log(request, user, db, "转交", "leader_opinion", opinion_id, data.reason)
    return ok(result, "负责人意见已转交，接收人需重新签收")


@router.put("/leader-opinions/{opinion_id}/sign")
def sign_leader_opinion(
    opinion_id: int, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db), _perm: User = Depends(require_permission("/meetings/feedback:flow")),
):
    result = OpinionService(db).sign_leader_opinion(user, opinion_id)
    _log(request, user, db, "签收", "leader_opinion", opinion_id)
    return ok(result, "负责人意见已签收")


@router.put("/leader-opinions/{opinion_id}/submit-feedback")
def submit_leader_feedback(
    opinion_id: int, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db), _perm: User = Depends(require_permission("/meetings/feedback:flow")),
):
    result = OpinionService(db).submit_leader_feedback(user, opinion_id)
    _log(request, user, db, "提交反馈", "leader_opinion", opinion_id)
    return ok(result, "负责人反馈已提交")


@router.get("/leader-opinions/{opinion_id}/flow-records")
def leader_flow_records(
    opinion_id: int,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    return ok(OpinionService(db).leader_flow_records(user, opinion_id))


# ---- 被反馈单位 ----
@router.post("/meetings/{meeting_id}/feedback-units")
def add_feedback_unit(
    meeting_id: int, data: FeedbackUnitCreate, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
    # 审查人/参会人也可补充被反馈单位信息；编辑与删除另由服务层限定参会负责人
    _perm: User = Depends(require_any_permission("/meetings/feedback:edit", "/meetings/feedback:flow")),
):
    result = OpinionService(db).add_feedback_unit(user, meeting_id, data)
    _log(request, user, db, "新增", "feedback_unit", result["id"], result["unit_name"])
    return ok(result, "被反馈单位信息添加成功", 201)


@router.put("/feedback-units/{unit_id}")
def update_feedback_unit(
    unit_id: int, data: FeedbackUnitUpdate, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
    _perm: User = Depends(require_any_permission("/meetings/feedback:edit", "/meetings/feedback:flow")),
):
    result = OpinionService(db).update_feedback_unit(user, unit_id, data)
    _log(request, user, db, "修改", "feedback_unit", unit_id)
    return ok(result, "被反馈单位信息修改成功")


@router.delete("/feedback-units/{unit_id}")
def delete_feedback_unit(
    unit_id: int, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
    _perm: User = Depends(require_any_permission("/meetings/feedback:edit", "/meetings/feedback:flow")),
):
    OpinionService(db).delete_feedback_unit(user, unit_id)
    _log(request, user, db, "删除", "feedback_unit", unit_id)
    return ok(message="被反馈单位信息删除成功")


# ---- 参会人审查意见 ----
@router.post("/meetings/{meeting_id}/member-opinions")
def add_member_opinion(
    meeting_id: int, data: MemberOpinionCreate, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
    # 补充意见由参会人自行追加，具备反馈编辑权或流转权即可；服务层校验会议可见性
    _perm: User = Depends(require_any_permission("/meetings/feedback:edit", "/meetings/feedback:flow")),
):
    result = OpinionService(db).add_member_opinion(user, meeting_id, data)
    _log(request, user, db, "新增", "member_opinion", result["id"], result["review_unit"])
    return ok(result, "参会人审查意见添加成功", 201)


@router.put("/member-opinions/{opinion_id}")
def update_member_opinion(
    opinion_id: int, data: MemberOpinionUpdate, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    # 参会人/填写人维护自己名下的意见是待办操作，不要求「会议反馈编辑」权限码；
    # 服务层按 reviewer_id / creator_id / 管理员 校验归属与状态。
    result = OpinionService(db).update_member_opinion(user, opinion_id, data)
    _log(request, user, db, "修改", "member_opinion", opinion_id)
    return ok(result, "审查意见修改成功")


@router.delete("/member-opinions/{opinion_id}")
def delete_member_opinion(
    opinion_id: int, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    # 与编辑一致：仅本人待办意见可删除，归属由服务层校验。
    OpinionService(db).delete_member_opinion(user, opinion_id)
    _log(request, user, db, "删除", "member_opinion", opinion_id)
    return ok(message="审查意见删除成功")


@router.put("/member-opinions/{opinion_id}/submit")
def submit_opinion(
    opinion_id: int, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db), _perm: User = Depends(require_permission("/meetings/feedback:flow")),
):
    result = OpinionService(db).submit_opinion(user, opinion_id)
    _log(request, user, db, "提交", "member_opinion", opinion_id)
    return ok(result, "意见提交成功")


@router.put("/member-opinions/{opinion_id}/transfer")
def transfer_opinion(
    opinion_id: int, data: TransferRequest, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db), _perm: User = Depends(require_permission("/meetings/feedback:flow")),
):
    result = OpinionService(db).transfer_opinion(user, opinion_id, data.to_user_id, data.reason)
    _log(request, user, db, "转交", "member_opinion", opinion_id, data.reason)
    return ok(result, "意见已转交")


@router.put("/member-opinions/{opinion_id}/return")
def return_opinion(
    opinion_id: int, data: ReturnRequest, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db), _perm: User = Depends(require_permission("/meetings/feedback:flow")),
):
    result = OpinionService(db).return_opinion(user, opinion_id, data.return_reason)
    _log(request, user, db, "退回", "member_opinion", opinion_id, data.return_reason)
    return ok(result, "意见已退回")


@router.put("/member-opinions/{opinion_id}/lock")
def lock_opinion(
    opinion_id: int, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db), _perm: User = Depends(require_permission("/meetings/feedback:flow")),
):
    result = OpinionService(db).lock_opinion(user, opinion_id)
    _log(request, user, db, "锁定", "member_opinion", opinion_id)
    return ok(result, "意见已锁定，不可再修改")


@router.put("/member-opinions/{opinion_id}/unlock")
def unlock_opinion(
    opinion_id: int, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db), _perm: User = Depends(require_permission("/meetings/feedback:flow")),
):
    result = OpinionService(db).unlock_opinion(user, opinion_id)
    _log(request, user, db, "解锁", "member_opinion", opinion_id)
    return ok(result, "意见已解锁")


@router.put("/member-opinions/{opinion_id}/sign")
def sign_opinion(
    opinion_id: int, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db), _perm: User = Depends(require_permission("/meetings/feedback:flow")),
):
    result = OpinionService(db).sign_opinion(user, opinion_id)
    _log(request, user, db, "签收", "member_opinion", opinion_id)
    return ok(result, "已签收")


@router.put("/member-opinions/{opinion_id}/start-feedback")
def start_feedback(
    opinion_id: int, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db), _perm: User = Depends(require_permission("/meetings/feedback:flow")),
):
    result = OpinionService(db).start_feedback(user, opinion_id)
    _log(request, user, db, "开始反馈", "member_opinion", opinion_id)
    return ok(result, "已进入待反馈状态")


@router.put("/member-opinions/{opinion_id}/submit-feedback")
def submit_feedback(
    opinion_id: int, request: Request,
    user: User = Depends(get_current_user), db: Session = Depends(get_db), _perm: User = Depends(require_permission("/meetings/feedback:flow")),
):
    result = OpinionService(db).submit_feedback(user, opinion_id)
    _log(request, user, db, "提交反馈", "member_opinion", opinion_id)
    return ok(result, "反馈已提交")


@router.get("/member-opinions/{opinion_id}/flow-records")
def flow_records(
    opinion_id: int,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    return ok(OpinionService(db).flow_records(user, opinion_id))
