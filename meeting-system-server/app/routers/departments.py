"""部门管理接口。"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Department, Meeting, MeetingDeptAssignment, MemberOpinion, User
from app.schemas.common import serialize
from app.schemas.department import DepartmentCreate, DepartmentUpdate
from app.utils.deps import get_current_user, require_permission, require_roles
from app.utils.errors import BadRequestError, ConflictError, NotFoundError
from app.utils.response import ok

router = APIRouter(prefix="/departments", tags=["部门管理"])


def _tree(db: Session, parent_id: int | None = None, active_only: bool = False) -> list[dict]:
    query = db.query(Department).filter(Department.parent_id == parent_id)
    if active_only:
        query = query.filter(Department.is_active.is_(True))
    rows = query.order_by(Department.sort_order, Department.id).all()
    return [
        {**serialize(row, ["id", "name", "code", "level", "parent_id", "sort_order", "is_active"]),
         "children": _tree(db, row.id, active_only)}
        for row in rows
    ]


@router.get("")
def list_departments(
    user: User = Depends(require_roles("system_admin", "admin")),
    _: User = Depends(require_permission("/departments")),
    db: Session = Depends(get_db),
):
    rows = db.query(Department).order_by(Department.level, Department.sort_order, Department.id).all()
    return ok([serialize(r) for r in rows])


@router.get("/tree")
def department_tree(
    active_only: bool = Query(False),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ok(_tree(db, active_only=active_only))


@router.get("/{department_id}/children")
def department_children(
    department_id: int,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not db.query(Department).filter(Department.id == department_id).first():
        raise NotFoundError("部门不存在")
    rows = db.query(Department).filter(Department.parent_id == department_id).all()
    return ok([serialize(r) for r in rows])


@router.post("")
def create_department(
    data: DepartmentCreate,
    user: User = Depends(require_permission("/departments:edit")),
    db: Session = Depends(get_db),
):
    if db.query(Department).filter(Department.code == data.code).first():
        raise ConflictError("部门编码已存在")
    if data.parent_id and not db.query(Department).filter(Department.id == data.parent_id).first():
        raise BadRequestError("上级部门不存在")
    row = Department(**data.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return ok(serialize(row), "部门创建成功", 201)


@router.put("/{department_id}")
def update_department(
    department_id: int,
    data: DepartmentUpdate,
    user: User = Depends(require_permission("/departments:edit")),
    db: Session = Depends(get_db),
):
    row = db.query(Department).filter(Department.id == department_id).first()
    if not row:
        raise NotFoundError("部门不存在")
    if row.parent_id is None and data.parent_id:
        raise BadRequestError("一级部门不能设置上级部门")
    if data.code and data.code != row.code:
        if db.query(Department).filter(Department.code == data.code, Department.id != department_id).first():
            raise ConflictError("部门编码已存在")
    if data.parent_id and data.parent_id != row.parent_id:
        if not db.query(Department).filter(Department.id == data.parent_id).first():
            raise BadRequestError("上级部门不存在")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    db.commit()
    return ok(serialize(row), "部门修改成功")


@router.delete("/{department_id}")
def delete_department(
    department_id: int,
    user: User = Depends(require_permission("/departments:edit")),
    db: Session = Depends(get_db),
):
    row = db.query(Department).filter(Department.id == department_id).first()
    if not row:
        raise NotFoundError("部门不存在")

    # 级联范围：递归收集目标部门及其所有下级部门（子部门随父部门一并删除，无需逐层手动清理）。
    subtree_ids = [department_id]
    queue = [department_id]
    while queue:
        current = queue.pop()
        children = [
            r[0] for r in db.query(Department.id)
            .filter(Department.parent_id == current).all()
        ]
        subtree_ids.extend(children)
        queue.extend(children)

    # 对整棵子树做业务引用校验：历史业务数据不静默级联删除，命中时一次性列出全部原因。
    reasons = []
    users = db.query(User).filter(User.department_id.in_(subtree_ids)).count()
    if users:
        reasons.append(f"关联 {users} 个用户")
    meetings = db.query(Meeting).filter(Meeting.department_id.in_(subtree_ids)).count()
    if meetings:
        reasons.append(f"关联 {meetings} 个会议")
    assignments = db.query(MeetingDeptAssignment).filter(
        MeetingDeptAssignment.department_id.in_(subtree_ids)).count()
    if assignments:
        reasons.append(f"被 {assignments} 条会议参会部门指派引用")
    opinions = db.query(MemberOpinion).filter(MemberOpinion.department_id.in_(subtree_ids)).count()
    if opinions:
        reasons.append(f"关联 {opinions} 条成员意见")
    if reasons:
        raise ConflictError(
            "部门及其子部门下存在业务数据，无法删除：" + "、".join(reasons)
            + "。请先将相关数据转移或删除后再试。"
        )

    # 从最深层级开始删除，保证删除父部门时已无子部门指向它（满足 parent_id 外键约束）。
    ordered_ids = [
        r[0] for r in db.query(Department.id)
        .filter(Department.id.in_(subtree_ids))
        .order_by(Department.level.desc(), Department.id.desc()).all()
    ]
    for did in ordered_ids:
        db.query(Department).filter(Department.id == did).delete(synchronize_session=False)
    db.commit()
    return ok(message=f"部门删除成功，共删除 {len(ordered_ids)} 个部门")
