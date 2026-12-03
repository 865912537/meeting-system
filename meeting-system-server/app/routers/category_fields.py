"""会议类别自定义基础数据字段定义接口。"""
import json

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import CategoryField, MeetingCategory, User
from app.schemas.category_field import FieldsSave
from app.schemas.common import serialize
from app.utils.deps import get_current_user, require_permission
from app.utils.errors import BadRequestError, NotFoundError
from app.utils.response import ok

router = APIRouter(prefix="/meeting-categories", tags=["类别基础数据字段"])


def _field_dict(row: CategoryField) -> dict:
    data = serialize(row, [
        "id", "category_id", "field_key", "label", "field_type",
        "required", "placeholder", "sort_order", "is_active",
    ]) or {}
    try:
        data["options"] = json.loads(row.options or "[]")
    except (ValueError, TypeError):
        data["options"] = []
    return data


def _get_category(db: Session, category_id: int) -> MeetingCategory:
    row = db.query(MeetingCategory).filter(MeetingCategory.id == category_id).first()
    if not row:
        raise NotFoundError("会议类别不存在")
    return row


@router.get("/{category_id}/fields")
def list_fields(
    category_id: int,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_category(db, category_id)
    rows = db.query(CategoryField).filter(
        CategoryField.category_id == category_id
    ).order_by(CategoryField.sort_order, CategoryField.id).all()
    return ok([_field_dict(r) for r in rows])


@router.put("/{category_id}/fields")
def save_fields(
    category_id: int,
    data: FieldsSave,
    _: User = Depends(require_permission("/meeting-categories:edit")),
    db: Session = Depends(get_db),
):
    _get_category(db, category_id)
    keys = [f.field_key for f in data.fields if f.field_key]
    if len(keys) != len(set(keys)):
        raise BadRequestError("字段标识不能重复")
    for f in data.fields:
        if f.field_type == "select" and len(f.options) < 2:
            raise BadRequestError(f"下拉字段「{f.label}」至少需要 2 个选项")
        if f.field_type != "select":
            f.options = []

    rows = db.query(CategoryField).filter(
        CategoryField.category_id == category_id).all()
    by_id = {r.id: r for r in rows}
    by_key = {r.field_key: r for r in rows}
    keep_ids: set[int] = set()
    used_keys = set(by_key.keys())

    def _new_key() -> str:
        n = 1
        while f"field_{n}" in used_keys:
            n += 1
        key = f"field_{n}"
        used_keys.add(key)
        return key

    for index, item in enumerate(data.fields):
        # 优先按 id 匹配已有字段，编辑时保留原 field_key
        row = by_id.get(item.id) if item.id else None
        if row is None and item.field_key:
            row = by_key.get(item.field_key)
        if row is None:
            key = item.field_key or _new_key()
            row = CategoryField(category_id=category_id, field_key=key)
            db.add(row)
        keep_ids.add(row.id)
        row.label = item.label
        row.field_type = item.field_type
        row.options = json.dumps(item.options, ensure_ascii=False)
        row.required = item.required
        row.placeholder = item.placeholder
        row.sort_order = item.sort_order if item.sort_order else index
        row.is_active = item.is_active
    for row in rows:
        if row.id not in keep_ids:
            db.delete(row)
    db.commit()
    rows = db.query(CategoryField).filter(
        CategoryField.category_id == category_id
    ).order_by(CategoryField.sort_order, CategoryField.id).all()
    return ok([_field_dict(r) for r in rows], "基础数据字段保存成功")
