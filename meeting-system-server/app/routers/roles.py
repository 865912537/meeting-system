"""角色与权限管理接口。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Permission, Role, RolePermission, User, UserRole
from app.schemas.common import serialize
from app.schemas.role import PermissionGrant, RoleCreate, RoleUpdate
from app.utils.deps import require_permission, require_roles
from app.utils.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.utils.permission import PROTECTED_ROLE_CODES, PROTECTED_ROLE_IDS, is_super_admin
from app.utils.response import ok

router = APIRouter(tags=["角色权限"])


def _permission_tree(db: Session, parent_id: int | None = None) -> list[dict]:
    rows = (
        db.query(Permission)
        .filter(Permission.parent_id == parent_id, Permission.is_active.is_(True))
        .order_by(Permission.sort_order, Permission.id).all()
    )
    return [
        {**serialize(r, ["id", "name", "code", "parent_id", "type", "sort_order"]),
         "children": _permission_tree(db, r.id)}
        for r in rows
    ]


def _role_user_ids(db: Session, role_id: int) -> set[int]:
    ids = {r[0] for r in db.query(UserRole.user_id).filter(UserRole.role_id == role_id).all()}
    ids.update(r[0] for r in db.query(User.id).filter(User.role_id == role_id).all())
    return ids


def _role_dict(db: Session, role: Role) -> dict:
    return {
        **serialize(role, ["id", "name", "code", "description", "is_dept_leader",
                           "is_meeting_leader", "is_active"]),
        "user_count": len(_role_user_ids(db, role.id)),
    }


def _assert_role_manageable(current: User, role: Role) -> None:
    """内置角色（system_admin/admin）的改删与授权仅允许超级管理员操作。"""
    if is_super_admin(current):
        return
    if role.code in PROTECTED_ROLE_CODES or role.id in PROTECTED_ROLE_IDS:
        raise ForbiddenError("内置角色仅可由超级管理员修改")


@router.get("/roles")
def list_roles(
    _: User = Depends(require_roles("system_admin", "admin")),
    _perm: User = Depends(require_permission("/roles")),
    db: Session = Depends(get_db),
):
    rows = db.query(Role).order_by(Role.id).all()
    return ok({"items": [_role_dict(db, r) for r in rows], "total": len(rows)})


@router.post("/roles")
def create_role(
    data: RoleCreate,
    _: User = Depends(require_permission("/roles:edit")),
    db: Session = Depends(get_db),
):
    if db.query(Role).filter(Role.code == data.code).first():
        raise ConflictError("角色编码已存在")
    row = Role(**data.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return ok(_role_dict(db, row), "角色创建成功", 201)


@router.get("/roles/{role_id}")
def get_role(
    role_id: int,
    _: User = Depends(require_roles("system_admin", "admin")),
    _perm: User = Depends(require_permission("/roles")),
    db: Session = Depends(get_db),
):
    row = db.query(Role).filter(Role.id == role_id).first()
    if not row:
        raise NotFoundError("角色不存在")
    return ok(_role_dict(db, row))


@router.put("/roles/{role_id}")
def update_role(
    role_id: int,
    data: RoleUpdate,
    current: User = Depends(require_permission("/roles:edit")),
    db: Session = Depends(get_db),
):
    row = db.query(Role).filter(Role.id == role_id).first()
    if not row:
        raise NotFoundError("角色不存在")
    _assert_role_manageable(current, row)
    if data.code and data.code != row.code:
        if db.query(Role).filter(Role.code == data.code, Role.id != role_id).first():
            raise ConflictError("角色编码已存在")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    db.commit()
    return ok(_role_dict(db, row), "角色修改成功")


@router.delete("/roles/{role_id}")
def delete_role(
    role_id: int,
    current: User = Depends(require_permission("/roles:edit")),
    db: Session = Depends(get_db),
):
    row = db.query(Role).filter(Role.id == role_id).first()
    if not row:
        raise NotFoundError("角色不存在")
    _assert_role_manageable(current, row)
    if _role_user_ids(db, role_id):
        raise ConflictError("角色下存在用户，无法删除")
    db.query(RolePermission).filter(RolePermission.role_id == role_id).delete()
    db.delete(row)
    db.commit()
    return ok(message="角色删除成功")


@router.get("/roles/{role_id}/permissions")
def get_role_permissions(
    role_id: int,
    _: User = Depends(require_roles("system_admin", "admin")),
    _perm: User = Depends(require_permission("/roles")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Permission)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .filter(RolePermission.role_id == role_id).order_by(Permission.id).all()
    )
    return ok([serialize(r, ["id", "name", "code", "parent_id"]) for r in rows])


@router.put("/roles/{role_id}/permissions")
def set_role_permissions(
    role_id: int,
    data: PermissionGrant,
    current: User = Depends(require_permission("/roles:edit")),
    db: Session = Depends(get_db),
):
    role = db.query(Role).filter(Role.id == role_id).first()
    if not role:
        raise NotFoundError("角色不存在")
    _assert_role_manageable(current, role)
    ids = list(dict.fromkeys(data.permission_ids))
    if ids and db.query(Permission).filter(Permission.id.in_(ids)).count() != len(ids):
        raise BadRequestError("存在无效的权限ID")
    db.query(RolePermission).filter(RolePermission.role_id == role_id).delete()
    for pid in ids:
        db.add(RolePermission(role_id=role_id, permission_id=pid))
    db.commit()
    rows = (
        db.query(Permission)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .filter(RolePermission.role_id == role_id).order_by(Permission.id).all()
    )
    return ok({"role_id": role_id, "permissions": [serialize(r, ["id", "name", "code"]) for r in rows]},
              "权限设置成功")


@router.get("/permissions")
def list_permissions(
    _: User = Depends(require_roles("system_admin")),
    _perm: User = Depends(require_permission("/roles")),
    db: Session = Depends(get_db),
):
    rows = db.query(Permission).order_by(Permission.sort_order, Permission.id).all()
    return ok({"items": [serialize(r) for r in rows], "total": len(rows)})


@router.get("/permissions/tree")
def permissions_tree(
    _: User = Depends(require_roles("system_admin", "admin")),
    _perm: User = Depends(require_permission("/roles")),
    db: Session = Depends(get_db),
):
    return ok(_permission_tree(db))
