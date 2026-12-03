"""用户管理接口。"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import (
    Attachment, Meeting, MeetingDeptAssignment, MeetingPersonnel, MemberOpinion,
    OpinionFlowRecord, Role, User, UserRole,
)
from app.schemas.common import serialize
from app.schemas.user import UserCreate, UserUpdate
from app.services.auth_service import AuthService
from app.utils.deps import get_current_user, require_permission, require_roles
from app.utils.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.utils.permission import is_super_admin
from app.utils.response import ok, paginated
from app.utils.security import hash_password

router = APIRouter(prefix="/users", tags=["用户管理"])


def _user_dict(db: Session, user: User) -> dict:
    return {
        **serialize(user, ["id", "username", "real_name", "department_id", "role_id", "phone", "is_active"]),
        "is_super_admin": is_super_admin(user),
        "role_ids": user.role_ids,
        "department": serialize(user.department, ["id", "name", "code", "level"]) if user.department else None,
        "role": serialize(user.role, ["id", "name", "code", "is_dept_leader", "is_meeting_leader"]) if user.role else None,
        "roles": [
            serialize(r, ["id", "name", "code", "is_dept_leader", "is_meeting_leader"])
            for r in user.all_roles
        ],
    }


def _meeting_leader_user_ids(db: Session) -> set[int]:
    """拥有参会负责人标记或管理员角色的用户 ID（含主角色与多角色关联）。"""
    condition = or_(
        Role.is_meeting_leader.is_(True),
        Role.code.in_(("system_admin", "admin")),
    )
    ids = {
        r[0] for r in db.query(UserRole.user_id)
        .join(Role, Role.id == UserRole.role_id).filter(condition).all()
    }
    ids.update(
        r[0] for r in db.query(User.id)
        .join(Role, Role.id == User.role_id).filter(condition).all()
    )
    return ids


def _sync_roles(db: Session, user: User, role_ids: list[int]) -> None:
    """写入多角色关联，并把第一个角色设为主角色（兼容 role_id）。"""
    ids = list(dict.fromkeys(role_ids))
    if not ids:
        raise BadRequestError("至少选择一个角色")
    found = {r.id for r in db.query(Role).filter(Role.id.in_(ids)).all()}
    if len(found) != len(ids):
        raise BadRequestError("存在无效的角色ID")
    db.query(UserRole).filter(UserRole.user_id == user.id).delete(synchronize_session=False)
    user.role_id = ids[0]
    for rid in ids:
        db.add(UserRole(user_id=user.id, role_id=rid))


def _role_codes(db: Session, role_ids: list[int]) -> set[str]:
    if not role_ids:
        return set()
    return {r[0] for r in db.query(Role.code).filter(Role.id.in_(role_ids)).all()}


def _user_role_ids(db: Session, user_id: int) -> list[int]:
    ids = [r[0] for r in db.query(UserRole.role_id).filter(UserRole.user_id == user_id).all()]
    primary = db.query(User.role_id).filter(User.id == user_id).scalar()
    if primary:
        ids.append(primary)
    return list(dict.fromkeys(ids))


def _assert_role_assignable(db: Session, current: User, role_ids: list[int]) -> None:
    """只有内置超级管理员可以授予 system_admin 角色，防止提权。"""
    if is_super_admin(current):
        return
    if "system_admin" in _role_codes(db, role_ids):
        raise ForbiddenError("仅内置超级管理员可授予系统管理员角色")


def _assert_target_manageable(db: Session, current: User, target: User) -> None:
    """非超级管理员不得操作内置管理员账号或任何 system_admin 角色用户。"""
    if is_super_admin(current):
        return
    if is_super_admin(target):
        raise ForbiddenError("内置超级管理员账号仅可由其本人管理")
    if "system_admin" in _role_codes(db, _user_role_ids(db, target.id)):
        raise ForbiddenError("系统管理员账号仅可由内置超级管理员管理")


@router.get("")
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: str | None = None,
    _: User = Depends(require_roles("system_admin", "admin")),
    _perm: User = Depends(require_permission("/users")),
    db: Session = Depends(get_db),
):
    query = db.query(User).options(
        joinedload(User.department), joinedload(User.role),
        joinedload(User.role_links).joinedload(UserRole.role),
    )
    if keyword:
        query = query.filter(or_(User.username.contains(keyword), User.real_name.contains(keyword)))
    total = query.count()
    rows = query.order_by(User.id).offset((page - 1) * page_size).limit(page_size).all()
    return paginated([_user_dict(db, r) for r in rows], total, page, page_size)


@router.get("/search")
def search_users(
    keyword: str | None = None,
    limit: int = Query(30, ge=1, le=100),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(User).filter(User.is_active.is_(True))
    if keyword:
        query = query.filter(or_(User.username.contains(keyword), User.real_name.contains(keyword)))
    rows = query.order_by(User.id).limit(limit).all()
    leader_ids = _meeting_leader_user_ids(db)
    return ok([
        {"id": r.id, "real_name": r.real_name, "username": r.username,
         "department_id": r.department_id,
         "department_name": r.department.name if r.department else None,
         "is_meeting_leader": r.id in leader_ids}
        for r in rows
    ])


@router.get("/{user_id}")
def get_user(
    user_id: int,
    _: User = Depends(require_roles("system_admin", "admin")),
    _perm: User = Depends(require_permission("/users")),
    db: Session = Depends(get_db),
):
    row = (
        db.query(User).options(
            joinedload(User.department), joinedload(User.role),
            joinedload(User.role_links).joinedload(UserRole.role),
        ).filter(User.id == user_id).first()
    )
    if not row:
        raise NotFoundError("用户不存在")
    return ok(_user_dict(db, row))


@router.post("")
def create_user(
    data: UserCreate,
    current: User = Depends(require_permission("/users:edit")),
    db: Session = Depends(get_db),
):
    if db.query(User).filter(User.username == data.username).first():
        raise ConflictError("用户名已存在")
    payload = data.model_dump()
    role_ids = payload.pop("role_ids") or ([payload["role_id"]] if payload.get("role_id") else [])
    if not role_ids:
        raise BadRequestError("至少选择一个角色")
    _assert_role_assignable(db, current, role_ids)
    payload["role_id"] = role_ids[0]
    payload["password_hash"] = hash_password(payload.pop("password"))
    row = User(**payload)
    db.add(row)
    db.flush()
    _sync_roles(db, row, role_ids)
    db.commit()
    db.refresh(row)
    return ok(_user_dict(db, row), "用户创建成功", 201)


@router.put("/{user_id}")
def update_user(
    user_id: int,
    data: UserUpdate,
    current: User = Depends(require_permission("/users:edit")),
    db: Session = Depends(get_db),
):
    row = db.query(User).filter(User.id == user_id).first()
    if not row:
        raise NotFoundError("用户不存在")
    _assert_target_manageable(db, current, row)
    if is_super_admin(row):
        # 身份由 id=1 + username=admin 锁定，禁止通过编辑丢失最高权限
        immutable = {"username", "is_active", "role_id", "role_ids"} & set(data.model_dump(exclude_unset=True))
        if immutable:
            raise BadRequestError("内置超级管理员的用户名、状态和角色不可修改")
    if data.username and data.username != row.username:
        if db.query(User).filter(User.username == data.username, User.id != user_id).first():
            raise ConflictError("用户名已存在")
    payload = data.model_dump(exclude_unset=True)
    role_ids = payload.pop("role_ids", None)
    primary_role_id = payload.pop("role_id", None)
    if role_ids is not None or primary_role_id is not None:
        proposed = role_ids if role_ids is not None else ([primary_role_id] if primary_role_id else [])
        _assert_role_assignable(db, current, proposed)
    if "password" in payload:
        if len(payload["password"] or "") < 6:
            raise BadRequestError("密码至少6位")
        row.password_hash = hash_password(payload.pop("password"))
    for key, value in payload.items():
        setattr(row, key, value)
    if role_ids is not None or primary_role_id is not None:
        ids = role_ids if role_ids is not None else ([primary_role_id] if primary_role_id else [])
        _sync_roles(db, row, ids)
    db.commit()
    db.refresh(row)
    return ok(_user_dict(db, row), "用户修改成功")


@router.delete("/{user_id}")
def delete_user(
    user_id: int,
    current: User = Depends(require_permission("/users:edit")),
    db: Session = Depends(get_db),
):
    row = db.query(User).filter(User.id == user_id).first()
    if not row:
        raise NotFoundError("用户不存在")
    if is_super_admin(row):
        raise BadRequestError("内置超级管理员不可删除")
    if row.id == current.id:
        raise BadRequestError("不能删除当前登录用户")
    _assert_target_manageable(db, current, row)
    # 删除前显式检查业务引用，避免外键约束抛出 500；历史参会/意见记录不允许被静默删除。
    reasons: list[str] = []
    created = db.query(Meeting).filter(Meeting.creator_id == user_id).count()
    if created:
        reasons.append(f"发起过 {created} 个会议")
    personnel = db.query(MeetingPersonnel).filter(MeetingPersonnel.user_id == user_id).count()
    if personnel:
        reasons.append(f"参与了 {personnel} 条会议人员记录")
    opinions = db.query(MemberOpinion).filter(
        (MemberOpinion.creator_id == user_id)
        | (MemberOpinion.signed_by == user_id)
        | (MemberOpinion.locked_by == user_id)
    ).count()
    if opinions:
        reasons.append(f"关联 {opinions} 条成员意见")
    assigned = db.query(MeetingDeptAssignment).filter(MeetingDeptAssignment.assigned_by == user_id).count()
    if assigned:
        reasons.append(f"指派过 {assigned} 个参会部门")
    uploads = db.query(Attachment).filter(Attachment.uploader_id == user_id).count()
    if uploads:
        reasons.append(f"上传过 {uploads} 个附件")
    # 只统计仍关联有效意见的流转记录；意见已删除的孤立记录不应拦截账号删除
    flow_records = (
        db.query(OpinionFlowRecord)
        .join(MemberOpinion, OpinionFlowRecord.opinion_id == MemberOpinion.id)
        .filter(OpinionFlowRecord.operator_id == user_id)
        .count()
    )
    if flow_records:
        reasons.append(f"关联 {flow_records} 条意见流转记录")
    if reasons:
        raise ConflictError(
            "该用户已被业务数据引用，无法删除（"
            + "；".join(reasons)
            + "）。如需停用账号，请在编辑用户中将状态改为「禁用」。"
        )
    db.delete(row)
    db.commit()
    return ok(message="用户删除成功")
