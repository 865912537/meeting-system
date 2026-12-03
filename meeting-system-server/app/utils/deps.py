"""请求依赖注入：当前用户、角色守卫。"""
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Permission, RolePermission, User, UserRole
from app.utils.errors import ForbiddenError, UnauthorizedError
from app.utils.permission import is_super_admin
from app.utils.security import decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not token:
        raise UnauthorizedError("未提供访问令牌")
    payload = decode_access_token(token)
    if not payload or not payload.get("sub"):
        raise UnauthorizedError("令牌无效或已过期")
    user = (
        db.query(User)
        .options(
            joinedload(User.department), joinedload(User.role),
            joinedload(User.role_links).joinedload(UserRole.role),
        )
        .filter(User.id == int(payload["sub"]))
        .first()
    )
    if not user or not user.is_active:
        raise UnauthorizedError("用户不存在或已禁用")
    return user


def require_roles(*codes: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        # 内置超级管理员（id=1 且 admin）不依赖角色表，始终拥有最高权限
        if is_super_admin(user):
            return user
        if not set(codes) & set(user.role_codes):
            raise ForbiddenError("当前角色无权访问该功能")
        return user
    return dependency


def _permission_codes(db: Session, user: User) -> set[str]:
    """用户全部角色（主角色 + 多角色）所拥有的有效权限码。"""
    role_ids = user.role_ids or ([user.role_id] if user.role_id else [])
    if not role_ids:
        return set()
    rows = (
        db.query(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .filter(RolePermission.role_id.in_(role_ids), Permission.is_active.is_(True))
        .all()
    )
    return {r[0] for r in rows if r[0]}


def require_permission(code: str):
    """权限码守卫：内置超级管理员直通；其他账号必须在角色权限树中被授予该权限码。"""
    def dependency(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if is_super_admin(user):
            return user
        if code not in _permission_codes(db, user):
            name = db.query(Permission.name).filter(Permission.code == code).scalar() or code
            raise ForbiddenError(f"缺少「{name}」权限，请联系系统管理员授权")
        return user
    return dependency


def require_any_permission(*codes: str):
    """权限码守卫（任一满足）：内置超级管理员直通；其他账号拥有其中任一权限码即可。"""
    def dependency(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if is_super_admin(user):
            return user
        if not set(codes) & _permission_codes(db, user):
            raise ForbiddenError("缺少该操作所需的权限，请联系系统管理员授权")
        return user
    return dependency
