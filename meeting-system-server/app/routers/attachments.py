"""附件上传、下载、列表与删除接口。"""
import re
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Attachment, LeaderOpinion, MemberOpinion, User
from app.schemas.attachment import AttachmentBatchDelete
from app.schemas.common import serialize
from app.services.opinion_service import _leader_flags, _member_flags
from app.utils.deps import get_current_user, _permission_codes
from app.utils.permission import has_role, is_super_admin
from app.utils.errors import BadRequestError, ForbiddenError, NotFoundError
from app.utils.response import ok, paginated

router = APIRouter(prefix="/attachments", tags=["附件管理"])

ALLOWED_EXTENSIONS = {
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".zip", ".rar", ".jpg", ".jpeg", ".png",
}
RELATED_TYPES = {"meeting", "leader_opinion", "member_opinion", "project_info"}


def _check_edit_permission(db: Session, user: User, related_type: str,
                           related_id: int | None = None) -> None:
    """按附件归属对象校验编辑权限：
    - 会议/项目资料附件：会议编辑权，或会议发起/补录权（新建会议时即上传文件字段）；
    - 负责人意见附件：会议反馈编辑权，或当前负责人在可编辑状态下维护自己签收的意见；
    - 参会人审查意见附件：具备会议反馈编辑权，或为当前审查人/填写人在可编辑状态下
      维护自己名下的待办意见（不要求该权限码）。
    """
    if is_super_admin(user):
        return
    owned = _permission_codes(db, user)
    if related_type == "member_opinion":
        if "/meetings/feedback:edit" in owned:
            return
        if related_id is not None:
            op = db.query(MemberOpinion).filter(MemberOpinion.id == related_id).first()
            if op and _member_flags(db, user, op)["can_edit"]:
                return
        raise ForbiddenError("只能上传自己负责的审查意见附件，或获取「会议反馈编辑」权限")
    if related_type == "leader_opinion":
        if "/meetings/feedback:edit" in owned:
            return
        if related_id is not None:
            op = db.query(LeaderOpinion).filter(LeaderOpinion.id == related_id).first()
            if op and _leader_flags(db, user, op)["can_edit"]:
                return
        raise ForbiddenError("只能上传自己负责的负责人意见附件，或获取「会议反馈编辑」权限")
    if not ({"/meetings:edit", "/meetings/create", "/meetings/supplement"} & owned):
        raise ForbiddenError("缺少「会议编辑」权限，不可管理会议附件")


def _can_delete_attachment(db: Session, user: User, row: Attachment) -> bool:
    """上传人、管理员，或当前可编辑该意见的负责人/参会人可删除附件。"""
    if row.uploader_id == user.id or has_role(user, "system_admin", "admin"):
        return True
    if row.related_type == "member_opinion":
        op = db.query(MemberOpinion).filter(MemberOpinion.id == row.related_id).first()
        return bool(op and _member_flags(db, user, op)["can_edit"])
    if row.related_type == "leader_opinion":
        op = db.query(LeaderOpinion).filter(LeaderOpinion.id == row.related_id).first()
        return bool(op and _leader_flags(db, user, op)["can_edit"])
    return False


def _check_locked(db: Session, related_type: str, related_id: int) -> None:
    if related_type == "member_opinion":
        opinion = db.query(MemberOpinion).filter(MemberOpinion.id == related_id).first()
        if opinion and opinion.status == "locked":
            raise ForbiddenError("意见已锁定，不可修改附件")


def _safe_upload_name(original: str, suffix: str, when: datetime | None = None) -> str:
    """生成统一命名：上传时的文件名称_时间戳.后缀。

    原文件名去掉路径与非法字符；时间戳精确到微秒，避免同名文件互相覆盖。
    """
    stem = Path(original or "").name
    stem = Path(stem).stem
    stem = re.sub(r'[\\/:*?"<>|\r\n\t]', "_", stem).strip(" .")[:100] or "attachment"
    ts = (when or datetime.now()).strftime("%Y%m%d%H%M%S%f")
    return f"{stem}_{ts}{suffix}"


def _file_path(row: Attachment) -> Path:
    """将附件记录中的相对 URL 还原为磁盘绝对路径。"""
    from urllib.parse import unquote
    return settings.upload_path / unquote(row.file_path.replace("/uploads/", "")).lstrip("/")


def _detail(row: Attachment, uploader: User | None = None) -> dict:
    """统一的附件详情结构，供详情/列表/上传接口复用。"""
    return {
        **serialize(row, ["id", "file_name", "file_size", "file_type",
                          "related_type", "related_id", "field_key", "created_at"]),
        "file_path": row.file_path,
        "uploader": (
            {"id": uploader.id, "username": uploader.username, "real_name": uploader.real_name}
            if uploader else {"id": row.uploader_id, "username": None, "real_name": None}
        ),
    }


@router.post("/upload")
async def upload_attachment(
    file: UploadFile = File(...),
    related_type: str = Form(...),
    related_id: int = Form(...),
    field_key: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if related_type not in RELATED_TYPES:
        raise BadRequestError("无效的附件关联类型")
    _check_edit_permission(db, user, related_type, related_id)
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise BadRequestError("不支持的文件类型")
    content = await file.read()
    if len(content) > settings.max_upload_size:
        raise BadRequestError("文件大小超过 10MB 限制")
    if len(content) == 0:
        raise BadRequestError("文件内容为空")
    if db.query(Attachment).filter(
        Attachment.related_type == related_type, Attachment.related_id == related_id
    ).count() >= 10:
        raise BadRequestError("单个关联对象最多上传 10 个附件")
    _check_locked(db, related_type, related_id)

    # 统一存放在 file 根目录，不再按日期分子目录；文件名 = 原文件名_时间戳.后缀
    settings.upload_path.mkdir(parents=True, exist_ok=True)
    safe_name = _safe_upload_name(file.filename or "", suffix)
    target = settings.upload_path / safe_name
    target.write_bytes(content)

    from urllib.parse import quote
    row = Attachment(
        file_name=file.filename, file_path=f"/uploads/{quote(safe_name)}",
        file_size=len(content), file_type=file.content_type or suffix,
        related_type=related_type, related_id=related_id,
        field_key=field_key or None, uploader_id=user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return ok({
        **serialize(row, ["id", "file_name", "file_size", "file_type", "related_type", "related_id", "field_key", "created_at"]),
        "file_path": row.file_path,
        "uploader": {"id": user.id, "username": user.username, "real_name": user.real_name},
    }, "附件上传成功")


@router.get("")
def list_attachments(
    related_type: str = Query(...),
    related_id: int = Query(...),
    field_key: str | None = Query(default=None),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Attachment).filter(
        Attachment.related_type == related_type, Attachment.related_id == related_id)
    if field_key is not None:
        query = query.filter(Attachment.field_key == field_key)
    rows = query.order_by(Attachment.id).all()
    return paginated([serialize(r, [
        "id", "file_name", "file_size", "file_type", "related_type", "related_id", "field_key", "created_at"
    ]) for r in rows], len(rows), 1, len(rows) or 1)


@router.get("/{attachment_id}")
def get_attachment(
    attachment_id: int,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """附件详情（登录用户可读）。"""
    row = db.query(Attachment).filter(Attachment.id == attachment_id).first()
    if not row:
        raise NotFoundError("附件不存在")
    uploader = db.query(User).filter(User.id == row.uploader_id).first()
    return ok(_detail(row, uploader))


@router.delete("/batch")
def batch_delete_attachments(
    data: AttachmentBatchDelete,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """批量删除附件（上传人或管理员）。先全量校验，全部通过后再统一删除。"""
    ids = list(dict.fromkeys(data.ids))  # 去重且保持顺序
    rows = db.query(Attachment).filter(Attachment.id.in_(ids)).all()
    found = {row.id: row for row in rows}
    missing = [item for item in ids if item not in found]
    if missing:
        raise NotFoundError(f"附件不存在：{missing}")

    for row in rows:
        if not _can_delete_attachment(db, user, row):
            raise ForbiddenError("只能删除自己上传的附件，或自己负责的审查意见附件")
        _check_locked(db, row.related_type, row.related_id)
        _check_edit_permission(db, user, row.related_type, row.related_id)

    paths = [_file_path(row) for row in rows]
    for row in rows:
        db.delete(row)
    db.commit()
    for path in paths:
        if path.exists():
            path.unlink(missing_ok=True)
    return ok({"deleted": len(rows)}, f"成功删除 {len(rows)} 个附件")


@router.get("/{attachment_id}/download")
def download_attachment(
    attachment_id: int,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.query(Attachment).filter(Attachment.id == attachment_id).first()
    if not row:
        raise NotFoundError("附件不存在")
    path = _file_path(row)
    if not path.exists():
        raise NotFoundError("附件文件不存在")
    return FileResponse(path, filename=row.file_name)


@router.delete("/{attachment_id}")
def delete_attachment(
    attachment_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.query(Attachment).filter(Attachment.id == attachment_id).first()
    if not row:
        raise NotFoundError("附件不存在")
    if not _can_delete_attachment(db, user, row):
        raise ForbiddenError("只能删除自己上传的附件，或自己负责的审查意见附件")
    _check_locked(db, row.related_type, row.related_id)
    _check_edit_permission(db, user, row.related_type, row.related_id)
    path = _file_path(row)
    db.delete(row)
    db.commit()
    if path.exists():
        path.unlink(missing_ok=True)
    return ok(message="附件删除成功")
