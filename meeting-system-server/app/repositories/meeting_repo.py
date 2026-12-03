"""会议数据查询仓储。"""
from datetime import datetime, timedelta

from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import Meeting, MeetingPersonnel, User


def query_meetings(
    db: Session,
    visible_meeting_ids: list[int] | None,
    category_id: int | None = None,
    status: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    keyword: str | None = None,
):
    """visible_meeting_ids=None 表示不限制（超管可见全部）。"""
    query = (
        db.query(Meeting)
        .options(
            joinedload(Meeting.creator), joinedload(Meeting.category),
            joinedload(Meeting.department), selectinload(Meeting.personnel),
        )
    )
    if visible_meeting_ids is not None:
        query = query.filter(Meeting.id.in_(visible_meeting_ids or [-1]))
    if category_id:
        query = query.filter(Meeting.category_id == category_id)
    if status:
        query = query.filter(Meeting.status == status)
    if start_date:
        try:
            query = query.filter(Meeting.meeting_time_start >= datetime.fromisoformat(start_date))
        except ValueError:
            pass
    if end_date:
        try:
            # 兼容 date-only（补到当天 23:59:59）与带时分的 datetime-local 值
            end = datetime.fromisoformat(end_date)
            if "T" not in end_date:
                end = end.replace(hour=23, minute=59, second=59)
            query = query.filter(Meeting.meeting_time_start <= end)
        except ValueError:
            pass
    if keyword:
        query = query.filter(or_(Meeting.title.contains(keyword), Meeting.location.contains(keyword)))
    return query


def auto_update_status(db: Session) -> None:
    """会议开始 5 分钟后：pending → ongoing。"""
    threshold = datetime.now() - timedelta(minutes=5)
    rows = (
        db.query(Meeting)
        .filter(Meeting.status == "pending", Meeting.meeting_time_start <= threshold)
        .all()
    )
    for row in rows:
        row.status = "ongoing"
    if rows:
        db.commit()


def get_meeting(db: Session, meeting_id: int) -> Meeting | None:
    return (
        db.query(Meeting)
        .options(
            joinedload(Meeting.creator), joinedload(Meeting.category),
            joinedload(Meeting.department),
            selectinload(Meeting.personnel).joinedload(MeetingPersonnel.user),
            selectinload(Meeting.project_info),
        )
        .filter(Meeting.id == meeting_id).first()
    )


def get_personnel_names(db: Session, meeting_id: int, role_type: str) -> list[str]:
    rows = (
        db.query(User.real_name)
        .join(MeetingPersonnel, MeetingPersonnel.user_id == User.id)
        .filter(MeetingPersonnel.meeting_id == meeting_id, MeetingPersonnel.role_type == role_type)
        .all()
    )
    return [r[0] for r in rows]
