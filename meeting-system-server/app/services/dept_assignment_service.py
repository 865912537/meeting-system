"""参会部门指派：部门负责人把会议指定的参会部门流转指派到本级/下级具体人员。"""
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import (
    Attachment, Department, Meeting, MeetingDeptAssignment, MeetingPersonnel,
    MemberOpinion, OpinionFlowRecord, User,
)
from app.schemas.common import serialize
from app.utils.errors import BadRequestError, ForbiddenError, NotFoundError
from app.utils.permission import _get_subtree_ids, get_user_department, has_role, is_super_admin


def is_dept_leader(user: User) -> bool:
    """是否为部门负责人角色（管理员同样具备指派能力）。"""
    return any(r.is_dept_leader for r in user.all_roles) or has_role(
        user, "system_admin", "admin"
    )


def assignable_department_ids(db: Session, user: User) -> list[int]:
    """指派范围：当前用户所属部门及其下级部门。

    与「会议可见范围」不同，即使当前用户是一级/二级部门，也不放开到全部部门；
    内置超级管理员（根部门）仍通过部门子树覆盖全部部门。
    """
    if is_super_admin(user):
        return [d.id for d in db.query(Department).all()]
    dept = get_user_department(db, user)
    return _get_subtree_ids(db, dept.id) if dept else []


class DeptAssignmentService:
    def __init__(self, db: Session):
        self.db = db

    def _get_meeting(self, meeting_id: int) -> Meeting:
        meeting = self.db.query(Meeting).filter(Meeting.id == meeting_id).first()
        if not meeting:
            raise NotFoundError("会议不存在")
        return meeting

    def _get_assignment(self, assignment_id: int) -> MeetingDeptAssignment:
        row = self.db.query(MeetingDeptAssignment).filter(
            MeetingDeptAssignment.id == assignment_id).first()
        if not row:
            raise NotFoundError("部门指派记录不存在")
        return row

    def dept_assignments(self, user: User, meeting_id: int) -> list[dict]:
        """会议反馈页使用：列出参会部门及当前用户是否可指派。"""
        self._get_meeting(meeting_id)
        visible = assignable_department_ids(self.db, user)
        rows = (
            self.db.query(MeetingDeptAssignment)
            .filter(MeetingDeptAssignment.meeting_id == meeting_id)
            .order_by(MeetingDeptAssignment.id).all()
        )
        result = []
        for row in rows:
            assigner = self.db.query(User).filter(User.id == row.assigned_by).first() if row.assigned_by else None
            result.append({
                **serialize(row, ["id", "meeting_id", "department_id", "role_type",
                                  "status", "assigned_by", "assigned_at", "created_at"]),
                "department_name": row.department.name if row.department else None,
                "assigner_name": assigner.real_name if assigner else None,
                "can_assign": is_dept_leader(user) and row.department_id in visible,
                "assigned_names": [
                    p.user.real_name for p in row.personnel
                    if p.user and p.role_type == row.role_type
                ],
            })
        return result

    def assign(self, user: User, meeting_id: int, assignment_id: int, user_ids: list[int]) -> list[dict]:
        """把参会部门指派给本级/下级人员；重复指派会覆盖上一次结果。"""
        meeting = self._get_meeting(meeting_id)
        assignment = self._get_assignment(assignment_id)
        if assignment.meeting_id != meeting_id:
            raise BadRequestError("部门指派记录不属于该会议")

        visible = assignable_department_ids(self.db, user)
        if not is_dept_leader(user):
            raise ForbiddenError("只有部门负责人角色可指派参会人员")
        if assignment.department_id not in visible:
            raise ForbiddenError("无权指派该部门的参会人员")

        ids = list(dict.fromkeys(user_ids))
        if not ids:
            raise BadRequestError("请至少选择一位参会人员")

        targets = self.db.query(User).filter(User.id.in_(ids)).all()
        by_id = {u.id: u for u in targets}
        if len(by_id) != len(ids):
            raise BadRequestError("存在无效的用户ID")
        for uid in ids:
            target = by_id[uid]
            if not target.is_active:
                raise BadRequestError(f"用户「{target.real_name}」已禁用，不可指派")
            if target.department_id not in visible:
                raise BadRequestError("只能指派本级或下级部门人员")

        # 覆盖旧指派：清理上一次生成的人员与意见记录
        old_personnel = self.db.query(MeetingPersonnel).filter(
            MeetingPersonnel.dept_assignment_id == assignment_id).all()
        old_opinion_ids = [
            r[0] for r in self.db.query(MemberOpinion.id).filter(
                MemberOpinion.dept_assignment_id == assignment_id).all()
        ]
        if old_opinion_ids:
            self.db.query(Attachment).filter(
                Attachment.related_type == "member_opinion",
                Attachment.related_id.in_(old_opinion_ids)).delete(synchronize_session=False)
            self.db.query(OpinionFlowRecord).filter(
                OpinionFlowRecord.opinion_id.in_(old_opinion_ids)).delete(synchronize_session=False)
            self.db.query(MemberOpinion).filter(
                MemberOpinion.id.in_(old_opinion_ids)).delete(synchronize_session=False)
        for p in old_personnel:
            self.db.delete(p)

        for uid in ids:
            target = by_id[uid]
            self.db.add(MeetingPersonnel(
                meeting_id=meeting_id, user_id=uid,
                role_type=assignment.role_type, dept_assignment_id=assignment_id,
            ))
            # 参会人意见免签收：指派生成即视为已签收，接收人点进去直接填写
            opinion = MemberOpinion(
                meeting_id=meeting_id,
                review_unit=meeting.review_unit or target.department.name,
                content="",
                reviewer=target.real_name,
                creator_id=uid,
                reviewer_id=uid,
                department_id=target.department_id,
                status="pending",
                participant_status="signed",
                signed_at=datetime.now(),
                signed_by=uid,
                dept_assignment_id=assignment_id,
            )
            self.db.add(opinion)
            self.db.flush()
            self.db.add(OpinionFlowRecord(
                opinion_id=opinion.id, operator_id=user.id, action="assign",
                from_status="", to_status="signed",
                remark=f"由部门负责人 {user.real_name} 指派（免签收）",
            ))

        assignment.status = "assigned"
        assignment.assigned_by = user.id
        assignment.assigned_at = datetime.now()
        # 同步会议签收对象：新指派的人员加入签收清单（部门对象保持不变）
        from app.services.signature_service import sync_signatures
        sync_signatures(self.db, meeting_id)
        self.db.commit()
        return self.dept_assignments(user, meeting_id)
