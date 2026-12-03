"""会议参会部门指派：会议的参会方可先指定到部门，再由部门负责人指派到具体人员。"""
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.database import Base


class MeetingDeptAssignment(Base):
    __tablename__ = "meeting_dept_assignments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    meeting_id = Column(Integer, ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False, index=True)
    role_type = Column(String(20), nullable=False, default="member", comment="leader=参会负责人部门 member=参会人部门")
    status = Column(String(20), nullable=False, default="pending", index=True,
                    comment="pending=待指派 assigned=已指派")
    assigned_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    assigned_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    meeting = relationship("Meeting", back_populates="dept_assignments")
    department = relationship("Department")
    assigner = relationship("User", foreign_keys=[assigned_by])
    personnel = relationship("MeetingPersonnel", cascade="all, delete-orphan")
