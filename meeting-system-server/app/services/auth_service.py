"""认证业务逻辑：登录校验与用户资料组装。"""
from sqlalchemy.orm import Session, joinedload

from app.models import Permission, RolePermission, User, UserRole
from app.utils.errors import UnauthorizedError
from app.utils.permission import is_super_admin
from app.utils.security import verify_password
from app.schemas.common import serialize


def _role_dict(role) -> dict | None:
    if not role:
        return None
    return serialize(role, [
        "id", "name", "code", "description", "is_dept_leader", "is_meeting_leader",
    ])


class AuthService:
    def __init__(self, db: Session):
        self.db = db

    def authenticate(self, username: str, password: str) -> User:
        user = (
            self.db.query(User)
            .options(
                joinedload(User.department), joinedload(User.role),
                joinedload(User.role_links).joinedload(UserRole.role),
            )
            .filter(User.username == username)
            .first()
        )
        if not user or not user.is_active or not verify_password(password, user.password_hash):
            raise UnauthorizedError("用户名或密码错误")
        return user

    def permission_codes(self, user: User) -> list[str]:
        # 内置超级管理员拥有全部权限，不依赖角色权限表
        if is_super_admin(user):
            rows = (
                self.db.query(Permission.code)
                .filter(Permission.is_active.is_(True))
                .order_by(Permission.code).all()
            )
            return list(dict.fromkeys(r[0] for r in rows))
        role_ids = user.role_ids or ([user.role_id] if user.role_id else [])
        if not role_ids:
            return []
        rows = (
            self.db.query(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .filter(
                RolePermission.role_id.in_(role_ids),
                Permission.is_active.is_(True),
            )
            .order_by(Permission.code).all()
        )
        return list(dict.fromkeys(r[0] for r in rows))

    def profile(self, user: User) -> dict:
        dept = user.department
        role = user.role
        return {
            **serialize(user, ["id", "username", "real_name", "department_id", "role_id", "phone", "is_active"]),
            "is_super_admin": is_super_admin(user),
            "role_ids": user.role_ids,
            "department": serialize(dept, ["id", "name", "code", "level"]) if dept else None,
            "role": _role_dict(role),
            "roles": [_role_dict(r) for r in user.all_roles],
            "permissions": self.permission_codes(user),
        }
