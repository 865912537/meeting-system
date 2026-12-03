"""审查意见业务逻辑：三类意见 CRUD 与参会人意见状态机。"""
from datetime import datetime

from sqlalchemy.orm import Session, joinedload

from app.models import (
    Attachment, CategoryField, Department, FeedbackUnit, LeaderOpinion, Meeting,
    MemberOpinion, OpinionFlowRecord, ProjectInfo, User,
)
from app.schemas.common import serialize
from app.schemas.opinion import (
    FeedbackUnitCreate, FeedbackUnitUpdate, LeaderOpinionCreate,
    LeaderOpinionUpdate, MemberOpinionCreate, MemberOpinionUpdate,
)
from app.utils.errors import BadRequestError, ForbiddenError, NotFoundError
from app.utils.permission import (
    _get_subtree_ids, can_operate_opinion, can_view_meeting, has_role, is_meeting_leader, is_super_admin,
)
from app.services.meeting_service import _project_dict

RELATED_LEADER = "leader_opinion"
RELATED_MEMBER = "member_opinion"
RELATED_PROJECT = "project_info"


def _attachments(db: Session, related_type: str, related_id: int) -> list[dict]:
    rows = (
        db.query(Attachment)
        .filter(Attachment.related_type == related_type, Attachment.related_id == related_id)
        .order_by(Attachment.id).all()
    )
    return [serialize(a, ["id", "file_name", "file_size", "file_type", "created_at"]) for a in rows]


def _resolve_review_fields(db: Session, *, review_unit_id: int | None, reviewer_id: int | None,
                           review_unit: str | None, reviewer: str | None) -> dict:
    """把前端选择的审查单位(部门)/审查人(用户) ID 解析为关联字段与展示名称。

    - ID 优先：传了 ID 就以库中名称覆盖文本字段，保证展示与选择一致。
    - 审查人必须属于所选审查单位及其下级部门（参会部门→参会人 逻辑）。
    - 未传 ID 时保留文本，兼容历史数据与直接文本录入。
    """
    result: dict = {}
    unit_dept = None
    if review_unit_id is not None:
        unit_dept = db.query(Department).filter(Department.id == review_unit_id).first()
        if not unit_dept:
            raise BadRequestError("审查单位不存在")
        result["review_unit_id"] = review_unit_id
        result["review_unit"] = unit_dept.name
    elif review_unit is not None:
        result["review_unit"] = review_unit

    if reviewer_id is not None:
        reviewer_user = db.query(User).filter(User.id == reviewer_id).first()
        if not reviewer_user:
            raise BadRequestError("审查人不存在")
        if unit_dept and reviewer_user.department_id:
            if reviewer_user.department_id not in _get_subtree_ids(db, unit_dept.id):
                raise BadRequestError("审查人必须属于所选审查单位或其下级部门")
        result["reviewer_id"] = reviewer_id
        result["reviewer"] = reviewer_user.real_name
    elif reviewer is not None:
        result["reviewer"] = reviewer
    return result


def _participant_id(op: MemberOpinion) -> int:
    """参会人身份：优先「审查人」（所选人员），历史无审查人时回退到创建人。"""
    return op.reviewer_id or op.creator_id


def _member_flags(db: Session, user: User, op: MemberOpinion) -> dict:
    # 审查人（参会人）或当前填写人（创建人）均可操作该意见
    is_creator = _participant_id(op) == user.id or op.creator_id == user.id
    is_admin = has_role(user, "system_admin", "admin")
    dept_level = op.department.level if op.department else 99
    upper = can_operate_opinion(db, user, dept_level)
    editable = op.status in ("pending", "returned")
    return {
        "can_edit": editable and (is_admin or is_creator),
        "can_delete": op.status == "pending" and (is_admin or is_creator),
        "can_submit": is_creator and op.status in ("pending", "returned"),
        "can_return": upper and op.status in ("received", "locked"),
        "can_lock": upper and op.status == "received",
        "can_unlock": is_admin and op.status == "locked",
        "can_transfer": op.status in ("pending", "returned") and (is_admin or is_creator or upper),
        "can_sign": op.status != "locked" and is_creator and op.participant_status == "pending_sign",
        "can_start_feedback": op.status != "locked" and is_creator and op.participant_status == "signed",
        "can_submit_feedback": op.status != "locked" and is_creator and op.participant_status == "pending_feedback",
    }


def _member_dict(db: Session, user: User, op: MemberOpinion) -> dict:
    creator = op.creator
    return {
        **serialize(op, [
            "id", "meeting_id", "review_unit", "content", "feedback_at", "reviewer",
            "review_unit_id", "reviewer_id", "is_supplement",
            "status", "participant_status", "creator_id", "department_id",
            "return_reason", "locked_at", "locked_by", "signed_at", "signed_by",
        ]),
        "creator_name": creator.real_name if creator else None,
        "reviewer_name": op.reviewer_user.real_name if op.reviewer_user else None,
        "review_unit_name": op.review_unit_dept.name if op.review_unit_dept else None,
        "department_name": op.department.name if op.department else None,
        "attachments": _attachments(db, RELATED_MEMBER, op.id),
        **_member_flags(db, user, op),
    }


def _leader_participant_id(op: LeaderOpinion) -> int:
    """负责人身份：优先审查人，历史无审查人时回退到创建人。"""
    return op.reviewer_id or op.creator_id


def _leader_flags(db: Session, user: User, op: LeaderOpinion) -> dict:
    is_admin = is_super_admin(user) or has_role(user, "system_admin", "admin")
    is_owner = _leader_participant_id(op) == user.id
    is_leader = is_meeting_leader(user)
    pending_sign = op.participant_status == "pending_sign"
    return {
        # 转交后接收人必须先签收，再填写/编辑反馈
        "can_edit": is_leader and not pending_sign and (is_admin or is_owner),
        "can_delete": is_leader and not pending_sign and (is_admin or is_owner),
        "can_transfer": is_leader and not pending_sign and (is_admin or is_owner),
        "can_sign": is_leader and pending_sign and (is_admin or is_owner),
        "can_submit_feedback": is_leader and op.participant_status == "pending_feedback" and (is_admin or is_owner),
    }


def _leader_dict(db: Session, user: User, op: LeaderOpinion) -> dict:
    creator = op.creator
    return {
        **serialize(op, [
            "id", "meeting_id", "review_unit", "content", "feedback_at", "reviewer",
            "review_unit_id", "reviewer_id", "creator_id", "status", "participant_status",
            "signed_at", "signed_by",
        ]),
        "review_unit_name": op.review_unit_dept.name if op.review_unit_dept else None,
        "reviewer_name": op.reviewer_user.real_name if op.reviewer_user else None,
        "creator_name": creator.real_name if creator else None,
        "attachments": _attachments(db, RELATED_LEADER, op.id),
        **_leader_flags(db, user, op),
    }


class OpinionService:
    def __init__(self, db: Session):
        self.db = db

    def _get_meeting(self, meeting_id: int, user: User) -> Meeting:
        meeting = self.db.query(Meeting).filter(Meeting.id == meeting_id).first()
        if not meeting:
            raise NotFoundError("会议不存在")
        if not can_view_meeting(self.db, user, meeting):
            raise ForbiddenError("无权查看该会议")
        return meeting

    def _get_member(self, opinion_id: int) -> MemberOpinion:
        op = (
            self.db.query(MemberOpinion)
            .options(joinedload(MemberOpinion.department), joinedload(MemberOpinion.creator))
            .filter(MemberOpinion.id == opinion_id).first()
        )
        if not op:
            raise NotFoundError("审查意见不存在")
        return op

    def _get_leader(self, opinion_id: int) -> LeaderOpinion:
        op = (
            self.db.query(LeaderOpinion)
            .options(joinedload(LeaderOpinion.review_unit_dept), joinedload(LeaderOpinion.creator))
            .filter(LeaderOpinion.id == opinion_id).first()
        )
        if not op:
            raise NotFoundError("负责人意见不存在")
        return op

    def _record(self, op, user: User, action: str,
                from_status: str, to_status: str, remark: str | None = None,
                opinion_type: str = "member") -> None:
        self.db.add(OpinionFlowRecord(
            opinion_id=op.id, opinion_type=opinion_type, operator_id=user.id, action=action,
            from_status=from_status, to_status=to_status, remark=remark,
        ))

    # ---------- 反馈详情 ----------
    def feedback_detail(self, user: User, meeting_id: int) -> dict:
        meeting = self._get_meeting(meeting_id, user)
        leaders = (
            self.db.query(LeaderOpinion).filter(LeaderOpinion.meeting_id == meeting_id)
            .order_by(LeaderOpinion.id).all()
        )
        units = (
            self.db.query(FeedbackUnit).filter(FeedbackUnit.meeting_id == meeting_id)
            .order_by(FeedbackUnit.id).all()
        )
        members = (
            self.db.query(MemberOpinion)
            .options(joinedload(MemberOpinion.department), joinedload(MemberOpinion.creator))
            .filter(MemberOpinion.meeting_id == meeting_id).order_by(MemberOpinion.id).all()
        )
        info = self.db.query(ProjectInfo).filter(ProjectInfo.meeting_id == meeting_id).first()
        project = _project_dict(info)
        if project is not None:
            project["attachments"] = _attachments(self.db, RELATED_PROJECT, info.id)
        from app.routers.category_fields import _field_dict
        from app.services.meeting_service import _custom_values
        field_defs = self.db.query(CategoryField).filter(
            CategoryField.category_id == meeting.category_id,
            CategoryField.is_active.is_(True),
        ).order_by(CategoryField.sort_order, CategoryField.id).all()
        values = _custom_values(info)
        custom_fields = [{**_field_dict(f), "value": values.get(f.field_key)} for f in field_defs]
        field_files: dict[str, list[dict]] = {}
        for f in custom_fields:
            if f["field_type"] == "file" and info:
                field_files[f["field_key"]] = [
                    serialize(a, ["id", "file_name", "file_size", "created_at"])
                    for a in self.db.query(Attachment).filter(
                        Attachment.related_type == RELATED_PROJECT,
                        Attachment.related_id == info.id,
                        Attachment.field_key == f["field_key"],
                    ).order_by(Attachment.id).all()
                ]
        from app.services.dept_assignment_service import DeptAssignmentService
        return {
            "custom_fields": custom_fields,
            "field_files": field_files,
            "dept_assignments": DeptAssignmentService(self.db).dept_assignments(user, meeting_id),
            "meeting": {
                **serialize(meeting, [
                    "id", "title", "meeting_time_start", "meeting_time_end", "location",
                    "review_unit", "liaison", "assigned_leader", "category_id",
                    "supplement_reason", "status",
                ]),
                "is_supplement": meeting.is_supplement,
                "category": meeting.category.name if meeting.category else None,
                "current_leader_id": meeting.current_leader_id or meeting.creator_id,
                "current_leader_name": (
                    meeting.current_leader.real_name if meeting.current_leader
                    else (meeting.creator.real_name if meeting.creator else None)
                ),
                "department": {"id": meeting.department.id, "name": meeting.department.name} if meeting.department else None,
            },
            "leader_opinions": [_leader_dict(self.db, user, o) for o in leaders],
            "feedback_units": [serialize(u) for u in units],
            "member_opinions": [_member_dict(self.db, user, o) for o in members],
            "project_info": project,
            "flow_records": [
                serialize(r, ["id", "opinion_id", "opinion_type", "action", "from_status", "to_status", "remark", "created_at"])
                for r in self.db.query(OpinionFlowRecord)
                .filter(OpinionFlowRecord.opinion_id.in_([o.id for o in members]),
                        OpinionFlowRecord.opinion_type == "member").all()
            ],
        }

    # ---------- 参会负责人意见 ----------
    def add_leader_opinion(self, user: User, meeting_id: int, data: LeaderOpinionCreate) -> dict:
        self._get_meeting(meeting_id, user)
        if not is_meeting_leader(user):
            raise ForbiddenError("仅参会负责人角色可添加参会负责人意见")
        fields = _resolve_review_fields(
            self.db, review_unit_id=data.review_unit_id, reviewer_id=data.reviewer_id,
            review_unit=data.review_unit, reviewer=data.reviewer,
        )
        if not fields.get("review_unit"):
            raise BadRequestError("请选择审查单位")
        row = LeaderOpinion(
            meeting_id=meeting_id, content=data.content,
            feedback_at=data.feedback_at or datetime.now(),
            creator_id=user.id, status="pending", participant_status="signed", **fields,
        )
        self.db.add(row)
        self.db.flush()
        self._record(row, user, "create", "", "pending", "创建负责人意见", opinion_type="leader")
        self.db.commit()
        return _leader_dict(self.db, user, self._get_leader(row.id))

    def update_leader_opinion(self, user: User, opinion_id: int, data: LeaderOpinionUpdate) -> dict:
        row = self._get_leader(opinion_id)
        if not is_meeting_leader(user):
            raise ForbiddenError("仅参会负责人角色可修改参会负责人意见")
        flags = _leader_flags(self.db, user, row)
        if not flags["can_edit"]:
            raise ForbiddenError("请先签收负责人意见，或仅当前负责人可修改")
        payload = data.model_dump(exclude_unset=True)
        fields = _resolve_review_fields(
            self.db, review_unit_id=payload.pop("review_unit_id", None),
            reviewer_id=payload.pop("reviewer_id", None),
            review_unit=payload.pop("review_unit", None), reviewer=payload.pop("reviewer", None),
        )
        old_participant = row.participant_status
        for key, value in {**payload, **fields}.items():
            setattr(row, key, value)
        # 签收后第一次填写即进入待反馈，便于后续提交
        if old_participant == "signed" and payload.get("content"):
            row.participant_status = "pending_feedback"
            self._record(row, user, "fill", old_participant, "pending_feedback",
                         "负责人填写反馈意见", opinion_type="leader")
        self.db.commit()
        return _leader_dict(self.db, user, self._get_leader(opinion_id))

    def delete_leader_opinion(self, user: User, opinion_id: int) -> None:
        row = self._get_leader(opinion_id)
        if not is_meeting_leader(user):
            raise ForbiddenError("仅参会负责人角色可删除参会负责人意见")
        if not _leader_flags(self.db, user, row)["can_delete"]:
            raise ForbiddenError("仅当前负责人可删除，且待签收状态不可删除")
        self.db.query(Attachment).filter(
            Attachment.related_type == RELATED_LEADER, Attachment.related_id == opinion_id).delete()
        self.db.query(OpinionFlowRecord).filter(
            OpinionFlowRecord.opinion_id == opinion_id,
            OpinionFlowRecord.opinion_type == "leader").delete()
        self.db.delete(row)
        self.db.commit()

    def transfer_leader_opinion(self, user: User, opinion_id: int, to_user_id: int,
                                reason: str | None = None) -> dict:
        """转交参会负责人意见：接收人必须是参会负责人，且重新签收后继续反馈。"""
        row = self._get_leader(opinion_id)
        if not _leader_flags(self.db, user, row)["can_transfer"]:
            raise ForbiddenError("仅当前参会负责人、上级或管理员可转交")
        target = self.db.query(User).filter(User.id == to_user_id).first()
        if not target:
            raise NotFoundError("接收人不存在")
        if not target.is_active:
            raise BadRequestError("接收人已禁用，不可转交")
        if not is_meeting_leader(target):
            raise BadRequestError("只能转交给具备参会负责人角色的用户")
        old_owner_id = _leader_participant_id(row)
        if target.id == old_owner_id:
            raise BadRequestError("接收人就是当前负责人，无需转交")
        # 接收人须在审查单位（或原负责人部门）本级及下级范围内
        old_owner = self.db.query(User).filter(User.id == old_owner_id).first()
        dept_id = row.review_unit_id or (old_owner.department_id if old_owner else None)
        if dept_id and target.department_id not in _get_subtree_ids(self.db, dept_id):
            raise BadRequestError("只能转交给本级或下级部门的参会负责人")

        old_owner_name = old_owner.real_name if old_owner else "原负责人"
        row.reviewer_id = target.id
        row.creator_id = target.id
        row.reviewer = target.real_name
        row.content = ""
        row.feedback_at = None
        row.status = "pending"
        row.participant_status = "pending_sign"
        row.signed_at = None
        row.signed_by = None
        note = f"由 {user.real_name} 转交：{old_owner_name} → {target.real_name}"
        if reason:
            note += f"（{reason}）"
        self._record(row, user, "transfer", "pending_sign", "pending_sign", note, opinion_type="leader")
        self.db.commit()
        return _leader_dict(self.db, user, self._get_leader(opinion_id))

    def sign_leader_opinion(self, user: User, opinion_id: int) -> dict:
        row = self._get_leader(opinion_id)
        if not _leader_flags(self.db, user, row)["can_sign"]:
            raise ForbiddenError("仅当前接收人可签收负责人意见")
        old = row.participant_status
        row.participant_status = "signed"
        row.signed_at = datetime.now()
        row.signed_by = user.id
        self._record(row, user, "sign", old, "signed", "负责人签收", opinion_type="leader")
        self.db.commit()
        return _leader_dict(self.db, user, self._get_leader(opinion_id))

    def submit_leader_feedback(self, user: User, opinion_id: int) -> dict:
        row = self._get_leader(opinion_id)
        if not _leader_flags(self.db, user, row)["can_submit_feedback"]:
            raise ForbiddenError("仅当前负责人提交反馈")
        old = row.participant_status
        row.participant_status = "feedbacked"
        row.status = "received"
        row.feedback_at = datetime.now()
        if not (row.content or "").strip():
            row.content = "（参会负责人已反馈，未填写具体意见）"
        self._record(row, user, "submit_feedback", old, "feedbacked",
                     "负责人反馈已提交", opinion_type="leader")
        self.db.commit()
        return _leader_dict(self.db, user, self._get_leader(opinion_id))

    def leader_flow_records(self, user: User, opinion_id: int) -> list[dict]:
        self._get_leader(opinion_id)
        rows = (
            self.db.query(OpinionFlowRecord)
            .filter(OpinionFlowRecord.opinion_id == opinion_id,
                    OpinionFlowRecord.opinion_type == "leader")
            .order_by(OpinionFlowRecord.created_at, OpinionFlowRecord.id).all()
        )
        result = []
        for r in rows:
            operator = self.db.query(User).filter(User.id == r.operator_id).first()
            result.append({
                **serialize(r, ["id", "opinion_id", "opinion_type", "action", "from_status",
                                "to_status", "remark", "created_at"]),
                "operator_name": operator.real_name if operator else None,
            })
        return result

    # ---------- 被反馈单位 ----------
    def add_feedback_unit(self, user: User, meeting_id: int, data: FeedbackUnitCreate) -> dict:
        self._get_meeting(meeting_id, user)
        row = FeedbackUnit(
            meeting_id=meeting_id, unit_name=data.unit_name,
            contact_person=data.contact_person, contact_info=data.contact_info,
            feedback_at=data.feedback_at or datetime.now(), feedback_method=data.feedback_method,
        )
        self.db.add(row)
        self.db.commit()
        return serialize(row)

    def update_feedback_unit(self, user: User, unit_id: int, data: FeedbackUnitUpdate) -> dict:
        row = self.db.query(FeedbackUnit).filter(FeedbackUnit.id == unit_id).first()
        if not row:
            raise NotFoundError("被反馈单位信息不存在")
        if not is_meeting_leader(user):
            raise ForbiddenError("仅参会负责人角色可修改被反馈单位信息")
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(row, key, value)
        self.db.commit()
        return serialize(row)

    def delete_feedback_unit(self, user: User, unit_id: int) -> None:
        row = self.db.query(FeedbackUnit).filter(FeedbackUnit.id == unit_id).first()
        if not row:
            raise NotFoundError("被反馈单位信息不存在")
        if not is_meeting_leader(user):
            raise ForbiddenError("仅参会负责人角色可删除被反馈单位信息")
        self.db.delete(row)
        self.db.commit()

    # ---------- 参会人审查意见 ----------
    def add_member_opinion(self, user: User, meeting_id: int, data: MemberOpinionCreate) -> dict:
        self._get_meeting(meeting_id, user)
        fields = _resolve_review_fields(
            self.db, review_unit_id=data.review_unit_id, reviewer_id=data.reviewer_id,
            review_unit=data.review_unit, reviewer=data.reviewer,
        )
        if not fields.get("review_unit"):
            raise BadRequestError("请选择审查单位")
        # 意见归属部门 = 审查单位（未选则用当前用户部门），保证上级锁定/流转按审查部门层级判断
        dept_id = data.review_unit_id or user.department_id
        # 参会人意见免签收：创建即视为已签收，点进去直接填写/提交
        row = MemberOpinion(
            meeting_id=meeting_id, content=data.content, feedback_at=data.feedback_at,
            creator_id=user.id, department_id=dept_id,
            status="pending", participant_status="signed",
            signed_at=datetime.now(), signed_by=user.id,
            is_supplement=data.is_supplement,
            **fields,
        )
        self.db.add(row)
        self.db.flush()
        self._record(row, user, "create", "", "pending",
                     "补充意见" if data.is_supplement else "创建审查意见")
        self.db.commit()
        return _member_dict(self.db, user, self._get_member(row.id))

    def update_member_opinion(self, user: User, opinion_id: int, data: MemberOpinionUpdate) -> dict:
        op = self._get_member(opinion_id)
        if op.status == "locked":
            raise BadRequestError("意见已锁定，任何人不可修改")
        is_admin = has_role(user, "system_admin", "admin")
        # 参会人（审查人）与当前填写人都可以填写/修改自己负责的意见，
        # 不依赖「会议反馈编辑」权限码；该权限码仅用于管理他人意见。
        if not (is_super_admin(user) or is_admin
                or _participant_id(op) == user.id or op.creator_id == user.id):
            raise ForbiddenError("只能修改自己负责或创建的审查意见")
        flags = _member_flags(self.db, user, op)
        if not flags["can_edit"]:
            raise BadRequestError(f"当前状态 {op.status} 不可修改")
        payload = data.model_dump(exclude_unset=True)
        fields = _resolve_review_fields(
            self.db, review_unit_id=payload.pop("review_unit_id", None),
            reviewer_id=payload.pop("reviewer_id", None),
            review_unit=payload.pop("review_unit", None), reviewer=payload.pop("reviewer", None),
        )
        if "review_unit_id" in fields:
            payload["department_id"] = fields["review_unit_id"]
        old_participant = op.participant_status
        for key, value in {**payload, **fields}.items():
            setattr(op, key, value)
        # 填写内容后直接进入待提交反馈，做到"上报一次"（无需单独点开始反馈）
        if old_participant == "signed" and (op.content or "").strip():
            op.participant_status = "pending_feedback"
            self._record(op, user, "fill", old_participant, "pending_feedback", "参会人填写反馈意见")
        self.db.commit()
        return _member_dict(self.db, user, self._get_member(opinion_id))

    def delete_member_opinion(self, user: User, opinion_id: int) -> None:
        op = self._get_member(opinion_id)
        if op.status == "locked":
            raise BadRequestError("意见已锁定，不可删除")
        flags = _member_flags(self.db, user, op)
        if not flags["can_delete"]:
            raise BadRequestError("仅待处理状态可删除")
        self.db.query(Attachment).filter(
            Attachment.related_type == RELATED_MEMBER, Attachment.related_id == opinion_id).delete()
        self.db.query(OpinionFlowRecord).filter(OpinionFlowRecord.opinion_id == opinion_id).delete()
        self.db.delete(op)
        self.db.commit()

    def _transition(self, user: User, opinion_id: int, action: str,
                    allowed: tuple[str, ...], target: str, reason: str | None = None,
                    check_creator: bool = False, permission: str | None = None) -> dict:
        op = self._get_member(opinion_id)
        # 与前端 _member_flags 保持一致：审查人、填写人均可提交；超管直通
        if check_creator and not (is_super_admin(user) or _participant_id(op) == user.id or op.creator_id == user.id):
            raise ForbiddenError("只能操作自己的审查意见")
        if permission == "upper":
            dept_level = op.department.level if op.department else 99
            if not can_operate_opinion(self.db, user, dept_level):
                raise ForbiddenError("只有上级部门人员可执行该操作")
        elif permission == "admin" and not has_role(user, "system_admin", "admin"):
            raise ForbiddenError("仅管理员可执行该操作")
        if op.status not in allowed:
            raise BadRequestError(f"当前状态 {op.status} 不允许执行{action}")
        if action == "return" and not reason:
            raise BadRequestError("退回必须填写退回原因")
        old_status = op.status
        op.status = target
        if action in ("submit", "resubmit"):
            op.feedback_at = datetime.now()
            op.return_reason = None
        if action == "return":
            op.return_reason = reason
            op.locked_at = None
            op.locked_by = None
            op.participant_status = "pending_feedback"
        if action == "lock":
            op.locked_at = datetime.now()
            op.locked_by = user.id
        if action == "unlock":
            op.locked_at = None
            op.locked_by = None
        self._record(op, user, action, old_status, target, reason)
        self.db.commit()
        return _member_dict(self.db, user, self._get_member(opinion_id))

    def submit_opinion(self, user, opinion_id):
        op = self._get_member(opinion_id)
        action = "resubmit" if op.status == "returned" else "submit"
        return self._transition(user, opinion_id, action, ("pending", "returned"), "received",
                                check_creator=True)

    def return_opinion(self, user, opinion_id, reason):
        return self._transition(user, opinion_id, "return", ("received", "locked"), "returned",
                                reason=reason, permission="upper")

    def lock_opinion(self, user, opinion_id):
        return self._transition(user, opinion_id, "lock", ("received",), "locked", permission="upper")

    def unlock_opinion(self, user, opinion_id):
        return self._transition(user, opinion_id, "unlock", ("locked",), "received", permission="admin")

    def transfer_opinion(self, user: User, opinion_id: int, to_user_id: int, reason: str | None = None) -> dict:
        """转交参会人意见所有权给另一用户。

        规则：
        - 仅当前处理人（审查人/填写人）、上级部门人员或管理员可发起；
        - 接收人必须在本级或下级部门（受可见范围限制）；
        - 已锁定/已结束的意见不可转交；
        - 转交后 reviewer_id/creator_id 指向接收人，participant_status 复位为待签收，
          原处理人不再拥有操作权；全程写入流转记录。
        """
        op = self._get_member(opinion_id)
        if op.status == "locked":
            raise BadRequestError("意见已锁定，不可转交")
        if op.status == "received":
            raise BadRequestError("意见已提交接收，不可转交")
        flags = _member_flags(self.db, user, op)
        if not (flags["can_edit"] or flags["can_return"] or is_super_admin(user)):
            raise ForbiddenError("只有当前处理人、上级部门人员或管理员可转交")

        target = self.db.query(User).filter(User.id == to_user_id).first()
        if not target:
            raise NotFoundError("接收人不存在")
        if not target.is_active:
            raise BadRequestError("接收人已禁用，不可转交")
        if target.id == _participant_id(op):
            raise BadRequestError("接收人就是当前处理人，无需转交")
        # 接收人必须属于当前意见部门或其下级部门（本级+下级）
        dept_id = op.department_id
        if dept_id:
            allowed_ids = _get_subtree_ids(self.db, dept_id)
            if target.department_id not in allowed_ids:
                raise BadRequestError("只能转交给本级或下级部门人员")

        old_owner = _participant_id(op)
        old_reviewer = op.reviewer_id
        op.reviewer_id = target.id
        op.creator_id = target.id
        op.reviewer = target.real_name
        op.department_id = target.department_id
        op.participant_status = "pending_sign"
        op.signed_at = None
        op.signed_by = None
        op.content = ""
        old_user = self.db.query(User).filter(User.id == old_owner).first()
        transfer_note = (
            f"由 {user.real_name} 转交：{old_user.real_name if old_user else '原处理人'} → {target.real_name}"
            + (f"（{reason}）" if reason else "")
        )
        self._record(op, user, "transfer", op.status, op.status, transfer_note)
        self.db.commit()
        return _member_dict(self.db, user, self._get_member(opinion_id))

    def _participant_transition(self, user, opinion_id, action, allowed, target):
        op = self._get_member(opinion_id)
        if op.status == "locked":
            raise BadRequestError("意见已锁定，不可进行签收/反馈等操作")
        if _participant_id(op) != user.id and not has_role(user, "system_admin", "admin"):
            raise ForbiddenError("只能操作自己接收到的会议意见")
        if op.participant_status not in allowed:
            raise BadRequestError(f"当前参会人状态 {op.participant_status} 不允许执行该操作")
        old = op.participant_status
        op.participant_status = target
        if action == "sign":
            op.signed_at = datetime.now()
            op.signed_by = user.id
        if action == "start_feedback":
            op.status = "pending"
        if action == "submit_feedback":
            op.feedback_at = datetime.now()
            op.content = op.content or "（参会人已反馈，未填写具体意见）"
            op.status = "received"
        self.db.add(OpinionFlowRecord(
            opinion_id=op.id, operator_id=user.id, action=action,
            from_status=old, to_status=target, remark="参会人状态流转",
        ))
        self.db.commit()
        return _member_dict(self.db, user, self._get_member(opinion_id))

    def sign_opinion(self, user, opinion_id):
        return self._participant_transition(user, opinion_id, "sign", ("pending_sign",), "signed")

    def start_feedback(self, user, opinion_id):
        return self._participant_transition(user, opinion_id, "start_feedback", ("signed",), "pending_feedback")

    def submit_feedback(self, user, opinion_id):
        return self._participant_transition(user, opinion_id, "submit_feedback", ("pending_feedback",), "feedbacked")

    def flow_records(self, user: User, opinion_id: int) -> list[dict]:
        op = self._get_member(opinion_id)
        rows = (
            self.db.query(OpinionFlowRecord)
            .filter(OpinionFlowRecord.opinion_id == op.id,
                    OpinionFlowRecord.opinion_type == "member")
            .order_by(OpinionFlowRecord.created_at, OpinionFlowRecord.id).all()
        )
        result = []
        for r in rows:
            operator = self.db.query(User).filter(User.id == r.operator_id).first()
            result.append({
                **serialize(r, ["id", "opinion_id", "opinion_type", "action", "from_status",
                                "to_status", "remark", "created_at"]),
                "operator_name": operator.real_name if operator else None,
            })
        return result
