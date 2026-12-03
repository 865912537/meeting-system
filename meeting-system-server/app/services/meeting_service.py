"""会议业务逻辑：列表过滤、创建/补录、详情、编辑、删除、状态流转。"""
import json
from datetime import date, datetime

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import (
    Attachment, CategoryField, Department, FeedbackUnit, LeaderOpinion, Meeting,
    MeetingCategory, MeetingDeptAssignment, MeetingPersonnel, MemberOpinion,
    OpinionFlowRecord, ProjectInfo, Role, User, UserRole,
)
from app.routers.category_fields import _field_dict
from app.repositories import meeting_repo
from app.schemas.common import serialize
from app.schemas.meeting import MeetingCreate, MeetingUpdate
from app.utils.errors import BadRequestError, ForbiddenError, NotFoundError
from app.utils.permission import (
    can_create_meeting, can_delete_meeting, can_edit_meeting, can_view_meeting,
    expand_department_subtrees, get_user_department_subtree, get_visible_meeting_ids,
    has_role, is_meeting_leader, is_super_admin, meeting_leader_id,
)
from app.services.signature_service import sync_signatures, signature_list, auto_sign


def _custom_values(info: ProjectInfo | None) -> dict:
    if not info or not info.custom_data:
        return {}
    try:
        value = json.loads(info.custom_data)
        return value if isinstance(value, dict) else {}
    except (ValueError, TypeError):
        return {}


def _project_dict(info: ProjectInfo | None) -> dict | None:
    if not info:
        return None
    result = serialize(info, [
        "id", "road_name", "owner_unit", "design_unit", "build_attribute",
        "road_grade", "design_mileage", "start_point", "end_point",
        "plan_start_date", "build_period",
    ]) or {}
    result["custom_data"] = _custom_values(info)
    return result


def _meeting_item(row: Meeting, db: Session | None = None) -> dict:
    leaders, members = [], []
    for p in row.personnel or []:
        name = p.user.real_name if p.user else None
        if name:
            (leaders if p.role_type == "leader" else members).append(name)
    # 参会部门占位：未指派显示「部门（待指派）」，已指派显示部门名 + 实际人员
    dept_names = []
    for a in (row.dept_assignments or []):
        dept_name = a.department.name if a.department else None
        if not dept_name:
            continue
        if a.status == "pending":
            dept_names.append(f"{dept_name}（待指派）")
        else:
            names = [p.user.real_name for p in (a.personnel or []) if p.user]
            dept_names.append(f"{dept_name}（{'、'.join(names) or '已指派'}）")
    members = members + dept_names
    participants = leaders + members
    creator = row.creator
    leader = row.current_leader or creator
    return {
        **serialize(row, [
            "id", "title", "meeting_time_start", "meeting_time_end", "location",
            "review_unit", "liaison", "assigned_leader", "category_id",
            "supplement_reason", "status", "creator_id", "department_id", "created_at",
            "current_leader_id",
        ]),
        "category": row.category.name if row.category else None,
        "creator": {"id": creator.id, "real_name": creator.real_name} if creator else None,
        "current_leader": {"id": leader.id, "real_name": leader.real_name} if leader else None,
        "reviewer": {"real_name": row.assigned_leader} if row.assigned_leader else None,
        "department": {"id": row.department.id, "name": row.department.name} if row.department else None,
        "is_supplement": row.is_supplement,
        "leader_names": leaders,
        "member_names": members,
        "participants": ", ".join(participants),
        "participants_detail": {"leaders": leaders, "members": members},
        "has_feedback": bool(db and db.query(LeaderOpinion).filter(
            LeaderOpinion.meeting_id == row.id).count()),
        "signatures": signature_list(db, row.id)[0] if db else [],
        "all_signed": signature_list(db, row.id)[1] if db else False,
    }


def _meeting_leader_user_ids(db: Session, user_ids: list[int]) -> set[int]:
    """具备参会负责人角色（或管理员角色）的用户 ID 集合。"""
    if not user_ids:
        return set()
    condition = or_(
        Role.is_meeting_leader.is_(True),
        Role.code.in_(("system_admin", "admin")),
    )
    ids = {
        r[0] for r in db.query(UserRole.user_id)
        .join(Role, Role.id == UserRole.role_id)
        .filter(UserRole.user_id.in_(user_ids), condition).all()
    }
    ids.update(
        r[0] for r in db.query(User.id)
        .join(Role, Role.id == User.role_id)
        .filter(User.id.in_(user_ids), condition).all()
    )
    return ids


class MeetingService:
    def __init__(self, db: Session):
        self.db = db

    def list_meetings(
        self, user: User, page: int, page_size: int,
        category: str | None = None, category_id: int | None = None,
        status: str | None = None, start_date: str | None = None,
        end_date: str | None = None, keyword: str | None = None,
    ) -> dict:
        meeting_repo.auto_update_status(self.db)
        visible = get_visible_meeting_ids(self.db, user)
        cid = category_id
        if category:
            row = self.db.query(MeetingCategory).filter(MeetingCategory.name == category).first()
            cid = row.id if row else -1
        query = meeting_repo.query_meetings(
            self.db, visible, cid, status, start_date, end_date, keyword
        )
        total = query.count()
        rows = query.order_by(Meeting.meeting_time_start.desc()).offset((page - 1) * page_size).limit(page_size).all()
        return {
            "items": [_meeting_item(r, self.db) for r in rows],
            "total": total, "page": page, "page_size": page_size,
        }

    def _validate_personnel(self, user: User, data: MeetingCreate) -> None:
        # 参会负责人/参会部门/参会人统一限定为「当前用户部门及其下级」
        visible = get_user_department_subtree(self.db, user)
        dept = user.department
        leader_ids = list(dict.fromkeys(data.leader_ids))
        member_ids = list(dict.fromkeys(data.member_ids))
        member_dept_ids = list(dict.fromkeys(getattr(data, "member_dept_ids", None) or []))
        # 参会负责人非必填；参会部门与参会人二选一，至少填一项
        if not member_ids and not member_dept_ids:
            raise BadRequestError("至少选择一位参会人或一个参会部门")
        for uid in leader_ids:
            target = self.db.query(User).filter(User.id == uid).first()
            if not target:
                raise BadRequestError(f"参会负责人ID {uid} 不存在")
            if target.department_id not in visible:
                raise BadRequestError("参会负责人只能选择本级或下级部门人员")
        if set(leader_ids) - _meeting_leader_user_ids(self.db, leader_ids):
            raise BadRequestError("参会负责人只能选择具备参会负责人角色的人员")
        # 选择了参会部门时，参会人限定为这些部门及其下级部门的人员
        member_scope = expand_department_subtrees(self.db, member_dept_ids) if member_dept_ids else set(visible)
        for uid in member_ids:
            target = self.db.query(User).filter(User.id == uid).first()
            if not target:
                raise BadRequestError(f"参会人ID {uid} 不存在")
            if target.department_id not in member_scope:
                raise BadRequestError(
                    "参会人只能选择所选参会部门及其下级部门的人员"
                    if member_dept_ids else "参会人只能选择本级或下级部门人员")
        for did in member_dept_ids:
            if did not in visible:
                raise BadRequestError("参会部门只能选择本级或下级部门")
            if not self.db.query(Department).filter(Department.id == did).first():
                raise BadRequestError(f"参会部门ID {did} 不存在")
        if not self.db.query(MeetingCategory).filter(MeetingCategory.id == data.category_id).first():
            raise BadRequestError("会议类别不存在")

    def _apply_project(self, meeting_id: int, data) -> None:
        if not data:
            return
        # 兼容两种入参：创建时传 Pydantic 模型，编辑时经 model_dump 后为 dict
        if isinstance(data, dict):
            payload = dict(data)
        else:
            payload = data.model_dump(exclude_unset=True)
        custom = payload.pop("custom_data", None)
        mileage = payload.get("design_mileage")
        if mileage in ("", None):
            payload.pop("design_mileage", None)
        plan_date = payload.get("plan_start_date")
        if isinstance(plan_date, str):
            if not plan_date:
                payload.pop("plan_start_date", None)
            else:
                payload["plan_start_date"] = date.fromisoformat(plan_date[:10])
        info = self.db.query(ProjectInfo).filter(ProjectInfo.meeting_id == meeting_id).first()
        if custom is not None:
            payload["custom_data"] = json.dumps(custom, ensure_ascii=False)
        if info:
            for key, value in payload.items():
                setattr(info, key, value)
        else:
            self.db.add(ProjectInfo(meeting_id=meeting_id, **payload))

    def create_meeting(self, user: User, data: MeetingCreate, is_supplement: bool = False) -> dict:
        if not can_create_meeting(user):
            raise ForbiddenError("当前角色无权发起会议")
        if is_supplement and not (data.supplement_reason or "").strip():
            raise BadRequestError("补录会议必须填写补交原因")
        if data.meeting_time_end < data.meeting_time_start:
            raise BadRequestError("会议结束时间不能早于开始时间")
        self._validate_personnel(user, data)

        row = Meeting(
            title=data.title, meeting_time_start=data.meeting_time_start,
            meeting_time_end=data.meeting_time_end, location=data.location,
            review_unit=data.review_unit, liaison=data.liaison,
            assigned_leader=data.assigned_leader, category_id=data.category_id,
            supplement_reason=(data.supplement_reason or "").strip() or None,
            status=data.status or "pending", creator_id=user.id,
            department_id=user.department_id, current_leader_id=user.id,
        )
        self.db.add(row)
        self.db.flush()
        for uid in dict.fromkeys(data.leader_ids):
            self.db.add(MeetingPersonnel(meeting_id=row.id, user_id=uid, role_type="leader"))
        for uid in dict.fromkeys(data.member_ids):
            self.db.add(MeetingPersonnel(meeting_id=row.id, user_id=uid, role_type="member"))
        for did in dict.fromkeys(getattr(data, "member_dept_ids", None) or []):
            self.db.add(MeetingDeptAssignment(
                meeting_id=row.id, department_id=did, role_type="member", status="pending"))
        self._apply_project(row.id, data.project_info)
        sync_signatures(self.db, row.id)
        self.db.commit()
        return _meeting_item(meeting_repo.get_meeting(self.db, row.id), self.db)

    def get_detail(self, user: User, meeting_id: int) -> dict:
        row = meeting_repo.get_meeting(self.db, meeting_id)
        if not row:
            raise NotFoundError("会议不存在")
        if not can_view_meeting(self.db, user, row):
            raise ForbiddenError("无权查看该会议")
        result = _meeting_item(row, self.db)
        result["personnel"] = [
            {"id": p.id, "user_id": p.user_id, "real_name": p.user.real_name if p.user else None,
             "role_type": p.role_type, "dept_assignment_id": p.dept_assignment_id,
             "department_name": p.user.department.name if p.user and p.user.department else None}
            for p in (row.personnel or [])
        ]
        result["project_info"] = _project_dict(row.project_info)
        result["dept_assignments"] = [
            {
                **serialize(a, ["id", "department_id", "role_type", "status",
                                "assigned_by", "assigned_at"]),
                "department_name": a.department.name if a.department else None,
                "assigned_names": [
                    p.user.real_name for p in (a.personnel or []) if p.user
                ],
            }
            for a in (row.dept_assignments or [])
        ]
        fields = self.db.query(CategoryField).filter(
            CategoryField.category_id == row.category_id,
            CategoryField.is_active.is_(True),
        ).order_by(CategoryField.sort_order, CategoryField.id).all()
        values = _custom_values(row.project_info)
        result["custom_fields"] = [
            {**_field_dict(f), "value": values.get(f.field_key)}
            for f in fields
        ]
        result["attachments"] = [
            serialize(a, ["id", "file_name", "file_size", "file_type", "related_type", "related_id", "created_at"])
            for a in self.db.query(Attachment).filter(
                Attachment.related_type == "meeting", Attachment.related_id == meeting_id).all()
        ]
        return result

    def update_meeting(self, user: User, meeting_id: int, data: MeetingUpdate) -> dict:
        row = meeting_repo.get_meeting(self.db, meeting_id)
        if not row:
            raise NotFoundError("会议不存在")
        if not can_edit_meeting(self.db, user, row):
            raise ForbiddenError("无权修改该会议")
        payload = data.model_dump(exclude_unset=True)
        project = payload.pop("project_info", None)
        leader_ids = payload.pop("leader_ids", None)
        member_ids = payload.pop("member_ids", None)
        member_dept_ids = payload.pop("member_dept_ids", None)
        if payload.get("meeting_time_start") and payload.get("meeting_time_end"):
            if payload["meeting_time_end"] < payload["meeting_time_start"]:
                raise BadRequestError("会议结束时间不能早于开始时间")
        for key, value in payload.items():
            setattr(row, key, value)
        if leader_ids is not None or member_ids is not None or member_dept_ids is not None:
            # 参会负责人非必填；部门/人二选一至少填一项（仅当两者都提交时校验）
            if member_ids is not None and member_dept_ids is not None and not member_ids and not member_dept_ids:
                raise BadRequestError("至少选择一位参会人或一个参会部门")
            visible = get_user_department_subtree(self.db, user)
            if leader_ids is not None and set(leader_ids) - _meeting_leader_user_ids(self.db, leader_ids):
                raise BadRequestError("参会负责人只能选择具备参会负责人角色的人员")
            for did in member_dept_ids or []:
                if did not in visible:
                    raise BadRequestError("参会部门只能选择本级或下级部门")
            # 参会人限定为所选参会部门及其下级部门的人员
            member_scope = expand_department_subtrees(self.db, member_dept_ids) if member_dept_ids else set(visible)
            for uid in member_ids or []:
                target = self.db.query(User).filter(User.id == uid).first()
                if not target:
                    raise BadRequestError(f"参会人ID {uid} 不存在")
                if target.department_id not in member_scope:
                    raise BadRequestError(
                        "参会人只能选择所选参会部门及其下级部门的人员"
                        if member_dept_ids else "参会人只能选择本级或下级部门人员")
            # 清理旧的部门指派及其生成的人员/意见，再按新的人员与部门重建
            old_assignment_ids = [
                r[0] for r in self.db.query(MeetingDeptAssignment.id).filter(
                    MeetingDeptAssignment.meeting_id == meeting_id).all()
            ]
            if old_assignment_ids:
                old_opinion_ids = [
                    r[0] for r in self.db.query(MemberOpinion.id).filter(
                        MemberOpinion.dept_assignment_id.in_(old_assignment_ids)).all()
                ]
                if old_opinion_ids:
                    self.db.query(Attachment).filter(
                        Attachment.related_type == "member_opinion",
                        Attachment.related_id.in_(old_opinion_ids)).delete(synchronize_session=False)
                    self.db.query(OpinionFlowRecord).filter(
                        OpinionFlowRecord.opinion_id.in_(old_opinion_ids)).delete(synchronize_session=False)
                    self.db.query(MemberOpinion).filter(
                        MemberOpinion.id.in_(old_opinion_ids)).delete(synchronize_session=False)
                self.db.query(MeetingPersonnel).filter(
                    MeetingPersonnel.dept_assignment_id.in_(old_assignment_ids)).delete(synchronize_session=False)
            self.db.query(MeetingPersonnel).filter(
                MeetingPersonnel.meeting_id == meeting_id,
                MeetingPersonnel.dept_assignment_id.is_(None),
            ).delete(synchronize_session=False)
            self.db.query(MeetingDeptAssignment).filter(
                MeetingDeptAssignment.meeting_id == meeting_id).delete(synchronize_session=False)
            for uid in leader_ids or []:
                self.db.add(MeetingPersonnel(meeting_id=meeting_id, user_id=uid, role_type="leader"))
            for uid in member_ids or []:
                self.db.add(MeetingPersonnel(meeting_id=meeting_id, user_id=uid, role_type="member"))
            for did in dict.fromkeys(member_dept_ids or []):
                self.db.add(MeetingDeptAssignment(
                    meeting_id=meeting_id, department_id=did, role_type="member", status="pending"))
        if project is not None:
            self._apply_project(meeting_id, project)
        sync_signatures(self.db, meeting_id)
        self.db.commit()
        return _meeting_item(meeting_repo.get_meeting(self.db, meeting_id), self.db)

    def sign_meeting(self, user: User, meeting_id: int) -> dict:
        """用户查看会议时调用：自动签收其对应的参会人/部门，返回签收清单。"""
        row = self.db.query(Meeting).filter(Meeting.id == meeting_id).first()
        if not row:
            raise NotFoundError("会议不存在")
        if not can_view_meeting(self.db, user, row):
            raise ForbiddenError("无权查看该会议")
        signatures, all_signed = auto_sign(self.db, user, meeting_id)
        return {"signatures": signatures, "all_signed": all_signed}

    def delete_meeting(self, user: User, meeting_id: int) -> None:
        row = self.db.query(Meeting).filter(Meeting.id == meeting_id).first()
        if not row:
            raise NotFoundError("会议不存在")
        if not can_delete_meeting(user):
            raise ForbiddenError("仅系统管理员可删除会议")
        # 意见流转记录没有 meeting_id，只有 opinion_id；若直接删意见会留下
        # 指向不存在意见的孤立记录，并错误拦截意见操作人的账号删除。
        member_opinion_ids = [
            r[0] for r in self.db.query(MemberOpinion.id).filter(
                MemberOpinion.meeting_id == meeting_id).all()
        ]
        leader_opinion_ids = [
            r[0] for r in self.db.query(LeaderOpinion.id).filter(
                LeaderOpinion.meeting_id == meeting_id).all()
        ]
        project_ids = [
            r[0] for r in self.db.query(ProjectInfo.id).filter(
                ProjectInfo.meeting_id == meeting_id).all()
        ]
        # 会议本身、项目资料及两类意见的附件随会议一并清理
        self.db.query(Attachment).filter(
            Attachment.related_type == "meeting", Attachment.related_id == meeting_id,
        ).delete(synchronize_session=False)
        if project_ids:
            self.db.query(Attachment).filter(
                Attachment.related_type == "project_info",
                Attachment.related_id.in_(project_ids),
            ).delete(synchronize_session=False)
        if member_opinion_ids:
            self.db.query(Attachment).filter(
                Attachment.related_type == "member_opinion",
                Attachment.related_id.in_(member_opinion_ids),
            ).delete(synchronize_session=False)
            self.db.query(OpinionFlowRecord).filter(
                OpinionFlowRecord.opinion_id.in_(member_opinion_ids),
            ).delete(synchronize_session=False)
        if leader_opinion_ids:
            self.db.query(Attachment).filter(
                Attachment.related_type == "leader_opinion",
                Attachment.related_id.in_(leader_opinion_ids),
            ).delete(synchronize_session=False)
        for model in (LeaderOpinion, FeedbackUnit, MemberOpinion, ProjectInfo):
            self.db.query(model).filter(model.meeting_id == meeting_id).delete()
        self.db.delete(row)
        self.db.commit()

    def update_status(self, user: User, meeting_id: int, status: str) -> dict:
        row = self.db.query(Meeting).filter(Meeting.id == meeting_id).first()
        if not row:
            raise NotFoundError("会议不存在")
        # 状态流转仅会议当前负责人可操作（默认发起人；整体移交后为接收人）。
        # 超管为系统最高权限可直通；普通管理员不代改他人会议。
        if not is_super_admin(user) and meeting_leader_id(row) != user.id:
            raise ForbiddenError("只有本次会议当前负责人可以修改会议状态")
        # 状态闭环：待召开→进行中→待流转→已反馈→已结束；可回退一步；已结束为终态
        flow = ["pending", "ongoing", "pending_review", "feedback_completed", "completed"]
        if status not in flow:
            raise BadRequestError("无效的会议状态")
        current = row.status or "pending"
        if current == "completed":
            raise BadRequestError("会议已结束，状态不可再变更")
        if current == status:
            raise BadRequestError("会议已处于该状态")
        cur_idx, target_idx = flow.index(current), flow.index(status)
        if target_idx != cur_idx + 1 and target_idx != cur_idx - 1:
            raise BadRequestError(
                f"状态只能按顺序推进或回退一步（当前：{current}），不可跳转到 {status}")
        row.status = status
        self.db.commit()
        return {"id": row.id, "status": status}

    def handover_leader(self, user: User, meeting_id: int, to_user_id: int,
                        reason: str | None = None) -> dict:
        """会议负责人整体移交：状态推进权、参会负责人名单、名下负责人意见一并交给接收人。

        - 发起人保持不变（历史归属，仅用于审计/可见性）；
        - 当前负责人 current_leader_id 指向接收人；
        - meeting_personnel 中旧负责人的 leader 记录替换为接收人（A 退出、B 接替）；
        - 旧负责人名下的负责人意见全部转交接收人，内容清空并复位为待签收；
        - 接收人必须是启用的参会负责人角色用户，且在当前用户部门及下级范围内。
        """
        row = self.db.query(Meeting).filter(Meeting.id == meeting_id).first()
        if not row:
            raise NotFoundError("会议不存在")
        if not can_view_meeting(self.db, user, row):
            raise ForbiddenError("无权操作该会议")

        old_leader_id = meeting_leader_id(row)
        # 仅当前负责人、超管或管理员可发起整体移交
        if not (is_super_admin(user) or has_role(user, "system_admin", "admin")
                or old_leader_id == user.id):
            raise ForbiddenError("只有当前会议负责人或管理员可以移交负责人")

        target = self.db.query(User).filter(User.id == to_user_id).first()
        if not target:
            raise NotFoundError("接收人不存在")
        if not target.is_active:
            raise BadRequestError("接收人已禁用，不可移交")
        if not is_meeting_leader(target):
            raise BadRequestError("接收人必须是具备参会负责人角色的用户")
        if target.id == old_leader_id:
            raise BadRequestError("接收人就是当前负责人，无需移交")
        if not is_super_admin(user):
            scope = get_user_department_subtree(self.db, user)
            if target.department_id not in scope:
                raise BadRequestError("只能移交给本级或下级部门的参会负责人")

        old_leader = self.db.query(User).filter(User.id == old_leader_id).first()
        old_name = old_leader.real_name if old_leader else "原负责人"
        note = f"会议负责人整体移交：{old_name} → {target.real_name}"
        if reason:
            note += f"（{reason}）"

        # 1) 状态推进权转移；assigned_leader 展示字段同步
        row.current_leader_id = target.id
        row.assigned_leader = target.real_name

        # 2) 参会负责人名单：A 退出、B 接替
        leader_rows = (self.db.query(MeetingPersonnel)
                       .filter(MeetingPersonnel.meeting_id == meeting_id,
                               MeetingPersonnel.role_type == "leader",
                               MeetingPersonnel.user_id == old_leader_id).all())
        target_has_row = (self.db.query(MeetingPersonnel)
                          .filter(MeetingPersonnel.meeting_id == meeting_id,
                                  MeetingPersonnel.role_type == "leader",
                                  MeetingPersonnel.user_id == target.id).first())
        if target_has_row:
            for p in leader_rows:
                self.db.delete(p)
        elif leader_rows:
            leader_rows[0].user_id = target.id
            for p in leader_rows[1:]:
                self.db.delete(p)
        else:
            self.db.add(MeetingPersonnel(
                meeting_id=meeting_id, user_id=target.id, role_type="leader"))

        # 3) 旧负责人名下的负责人意见全部转交，内容清空并复位为待签收
        from app.services.opinion_service import _leader_participant_id
        opinions = (self.db.query(LeaderOpinion)
                    .filter(LeaderOpinion.meeting_id == meeting_id).all())
        for op in opinions:
            if _leader_participant_id(op) != old_leader_id:
                continue
            op.reviewer_id = target.id
            op.creator_id = target.id
            op.reviewer = target.real_name
            op.content = ""
            op.feedback_at = None
            op.status = "pending"
            op.participant_status = "pending_sign"
            op.signed_at = None
            op.signed_by = None
            self.db.add(OpinionFlowRecord(
                opinion_id=op.id, opinion_type="leader", operator_id=user.id,
                action="handover", from_status="pending_sign", to_status="pending_sign",
                remark=note,
            ))

        sync_signatures(self.db, meeting_id)
        self.db.commit()
        return _meeting_item(meeting_repo.get_meeting(self.db, meeting_id), self.db)
