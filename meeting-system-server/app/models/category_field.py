"""会议类别的自定义基础数据字段定义。"""
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint

from app.database import Base


class CategoryField(Base):
    __tablename__ = "category_fields"
    __table_args__ = (
        UniqueConstraint("category_id", "field_key", name="uq_category_field_key"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    category_id = Column(
        Integer, ForeignKey("meeting_categories.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    field_key = Column(String(50), nullable=False)
    label = Column(String(100), nullable=False)
    field_type = Column(String(20), nullable=False, default="text")
    options = Column(Text, default="[]")
    required = Column(Boolean, default=False)
    placeholder = Column(String(200))
    sort_order = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
