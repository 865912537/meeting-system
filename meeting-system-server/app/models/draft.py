"""会议草稿模型：每个账号仅保留一份未完成的会议录入内容。"""
from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.database import Base


class MeetingDraft(Base):
    __tablename__ = "meeting_drafts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    # 唯一约束保证「一个账号只能保存一个会议」
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, unique=True, index=True,
    )
    # create / supplement / edit，用于判断草稿与当前页面是否匹配
    mode = Column(String(20), nullable=False, default="create")
    edit_id = Column(Integer, nullable=True)
    category_id = Column(Integer, nullable=True)
    form_data = Column(JSON, nullable=False, default=dict)
    custom_fields = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    user = relationship("User")
