"""认证接口。"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas.auth import ChangePasswordRequest, LoginRequest
from app.services.auth_service import AuthService
from app.utils.deps import get_current_user
from app.utils.errors import BadRequestError
from app.utils.operation_log import log_operation
from app.utils.response import ok
from app.utils.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/login")
def login(data: LoginRequest, request: Request, db: Session = Depends(get_db)):
    service = AuthService(db)
    user = service.authenticate(data.username, data.password)
    token = create_access_token({"sub": str(user.id), "username": user.username})
    log_operation(db, user, request, "认证", "登录", resource_name=user.username)
    return ok({
        "access_token": token,
        "token_type": "Bearer",
        "user": service.profile(user),
    }, "登录成功")


@router.post("/logout")
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    log_operation(db, user, request, "认证", "登出", resource_name=user.username)
    return ok(message="已退出登录")


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return ok(AuthService(db).profile(user))


@router.put("/password")
def change_password(
    data: ChangePasswordRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(data.old_password, user.password_hash):
        raise BadRequestError("原密码不正确")
    user.password_hash = hash_password(data.new_password)
    db.commit()
    log_operation(db, user, request, "认证", "修改密码", resource_name=user.username)
    return ok(message="密码修改成功")
