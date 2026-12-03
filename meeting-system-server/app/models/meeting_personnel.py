from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.database import Base


class MeetingPersonnel(Base):
    __tablename__ = "meeting_personnel"

    id = Column(Integer, primary_key=True, autoincrement=True)
    meeting_id = Column(Integer, ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    role_type = Column(String(20), nullable=False, comment="leader=参会负责人 member=参会人")
    # 来源部门指派记录：由部门负责人流转指派产生时记录，便于重新指派时清理
    dept_assignment_id = Column(Integer, ForeignKey("meeting_dept_assignments.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    meeting = relationship("Meeting", back_populates="personnel")
    user = relationship("User")
