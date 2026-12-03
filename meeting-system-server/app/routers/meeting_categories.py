"""会议类别管理接口。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Meeting, MeetingCategory, User
from app.schemas.common import serialize
from app.schemas.meeting_category import CategoryCreate, CategoryUpdate
from app.utils.deps import get_current_user, require_permission, require_roles
from app.utils.errors import BadRequestError, ConflictError, NotFoundError
from app.utils.response import ok

router = APIRouter(prefix="/meeting-categories", tags=["会议类别"])


def _build_tree(rows: list[MeetingCategory]) -> list[dict]:
    children: dict[int | None, list[MeetingCategory]] = {}
    for row in rows:
        children.setdefault(row.parent_id, []).append(row)
    for items in children.values():
        items.sort(key=lambda r: (r.sort_order, r.id))

    def build(parent_id: int | None) -> list[dict]:
        return [
            {**serialize(r, ["id", "name", "parent_id", "level", "sort_order", "is_active"]),
             "children": build(r.id)}
            for r in children.get(parent_id, [])
        ]

    return build(None)


@router.get("")
def list_categories(
    _: User = Depends(require_roles("system_admin", "admin")),
    db: Session = Depends(get_db),
):
    rows = db.query(MeetingCategory).order_by(MeetingCategory.sort_order, MeetingCategory.id).all()
    return ok({"items": [serialize(r) for r in rows], "total": len(rows)})


@router.get("/tree")
def category_tree(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.query(MeetingCategory).filter(MeetingCategory.is_active.is_(True)).all()
    return ok(_build_tree(rows))


@router.get("/{category_id}")
def get_category(
    category_id: int,
    _: User = Depends(require_roles("system_admin", "admin")),
    db: Session = Depends(get_db),
):
    row = db.query(MeetingCategory).filter(MeetingCategory.id == category_id).first()
    if not row:
        raise NotFoundError("会议类别不存在")
    return ok(serialize(row))


@router.post("")
def create_category(
    data: CategoryCreate,
    _: User = Depends(require_permission("/meeting-categories:edit")),
    db: Session = Depends(get_db),
):
    if data.parent_id and not db.query(MeetingCategory).filter(MeetingCategory.id == data.parent_id).first():
        raise BadRequestError("上级类别不存在")
    row = MeetingCategory(**data.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return ok(serialize(row), "会议类别创建成功", 201)


@router.put("/{category_id}")
def update_category(
    category_id: int,
    data: CategoryUpdate,
    _: User = Depends(require_permission("/meeting-categories:edit")),
    db: Session = Depends(get_db),
):
    row = db.query(MeetingCategory).filter(MeetingCategory.id == category_id).first()
    if not row:
        raise NotFoundError("会议类别不存在")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    db.commit()
    return ok(serialize(row), "会议类别修改成功")


def _collect_category_subtree(db: Session, category_id: int) -> list[int]:
    """递归收集类别及其所有子孙类别 ID（支持直接删除 L1 整棵子树）。"""
    ids = [category_id]
    children = db.query(MeetingCategory.id).filter(MeetingCategory.parent_id == category_id).all()
    for (child_id,) in children:
        ids.extend(_collect_category_subtree(db, child_id))
    return ids


@router.delete("/{category_id}")
def delete_category(
    category_id: int,
    _: User = Depends(require_permission("/meeting-categories:edit")),
    db: Session = Depends(get_db),
):
    from app.models import CategoryField

    row = db.query(MeetingCategory).filter(MeetingCategory.id == category_id).first()
    if not row:
        raise NotFoundError("会议类别不存在")
    # 级联范围：目标类别及其所有子孙类别（L1 可直接删除整棵子树）
    subtree_ids = _collect_category_subtree(db, category_id)
    used = db.query(Meeting.id).filter(Meeting.category_id.in_(subtree_ids)).first()
    if used:
        raise ConflictError("该类别或其子类别已被会议使用，无法删除")
    # 先删字段定义，再删类别（避免外键约束问题）
    db.query(CategoryField).filter(CategoryField.category_id.in_(subtree_ids)).delete(synchronize_session=False)
    db.query(MeetingCategory).filter(MeetingCategory.id.in_(subtree_ids)).delete(synchronize_session=False)
    db.commit()
    return ok(message=f"会议类别删除成功（含 {len(subtree_ids) - 1} 个子类别）" if len(subtree_ids) > 1 else "会议类别删除成功")
