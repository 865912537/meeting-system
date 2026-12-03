from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from datetime import datetime

from app.database import Base


class Permission(Base):
    __tablename__ = "permissions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), nullable=False)
    code = Column(String(50), unique=True, nullable=False)
    parent_id = Column(Integer, ForeignKey("permissions.id"), nullable=True)
    type = Column(String(20), nullable=False, default="menu")
    sort_order = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)
