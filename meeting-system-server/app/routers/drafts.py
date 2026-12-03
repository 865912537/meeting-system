"""会议草稿接口：按用户维度保存，一个账号只有一份，重复保存即覆盖。"""
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import MeetingDraft, User
from app.schemas.draft import DraftSave
from app.utils.deps import get_current_user
from app.utils.errors import BadRequestError
from app.utils.response import ok

router = APIRouter(prefix="/drafts", tags=["会议草稿"])


def _draft_dict(row: MeetingDraft) -> dict:
    return {
        "id": row.id,
        "mode": row.mode,
        "edit_id": row.edit_id,
        "category_id": row.category_id,
        "form_data": row.form_data or {},
        "custom_fields": row.custom_fields or [],
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.get("")
def get_draft(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.query(MeetingDraft).filter(MeetingDraft.user_id == user.id).first()
    return ok(_draft_dict(row) if row else None)


@router.put("")
def save_draft(
    data: DraftSave,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.query(MeetingDraft).filter(MeetingDraft.user_id == user.id).first()
    if row is None:
        row = MeetingDraft(user_id=user.id)
        db.add(row)
    row.mode = data.mode
    row.edit_id = data.edit_id
    row.category_id = data.category_id
    row.form_data = data.form_data
    row.custom_fields = data.custom_fields
    row.updated_at = datetime.now()
    try:
        db.commit()
    except (TypeError, ValueError) as exc:
        db.rollback()
        raise BadRequestError(f"草稿内容包含无法保存的数据：{exc}")
    db.refresh(row)
    return ok(_draft_dict(row), "草稿已保存")


@router.delete("")
def delete_draft(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(MeetingDraft).filter(MeetingDraft.user_id == user.id).delete(
        synchronize_session=False
    )
    db.commit()
    return ok(None, "草稿已删除")
