from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Integer, String
from sqlalchemy.orm import relationship

from app.database import Base


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), unique=True, nullable=False)
    code = Column(String(30), unique=True, nullable=False)
    description = Column(String(200))
    # 部门负责人角色：拥有该角色的用户即为其所在部门的负责人，可流转指派参会人员
    is_dept_leader = Column(Boolean, default=False)
    # 参会负责人角色：拥有该角色的用户可作为会议参会负责人，并维护参会负责人意见
    is_meeting_leader = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    users = relationship("User", back_populates="role")
    user_links = relationship("UserRole", back_populates="role", cascade="all, delete-orphan")
