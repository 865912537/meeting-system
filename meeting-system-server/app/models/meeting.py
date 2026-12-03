from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class Meeting(Base):
    __tablename__ = "meetings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(200), nullable=False)
    meeting_time_start = Column(DateTime, nullable=False, index=True)
    meeting_time_end = Column(DateTime, nullable=False)
    location = Column(String(200), nullable=False)
    review_unit = Column(String(200), nullable=False)
    liaison = Column(String(50))
    assigned_leader = Column(String(50))
    category_id = Column(Integer, ForeignKey("meeting_categories.id"), nullable=False, index=True)
    supplement_reason = Column(String(500))
    status = Column(String(20), default="pending", index=True)
    creator_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False, index=True)
    # 当前会议负责人：默认等于发起人；整体移交后指向接收人，独占状态推进权
    current_leader_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    category = relationship("MeetingCategory")
    creator = relationship("User", foreign_keys=[creator_id])
    current_leader = relationship("User", foreign_keys=[current_leader_id])
    department = relationship("Department")
    personnel = relationship("MeetingPersonnel", back_populates="meeting", cascade="all, delete-orphan")
    dept_assignments = relationship("MeetingDeptAssignment", back_populates="meeting", cascade="all, delete-orphan")
    project_info = relationship("ProjectInfo", back_populates="meeting", uselist=False, cascade="all, delete-orphan")
    signatures = relationship("MeetingSignature", back_populates="meeting", cascade="all, delete-orphan")

    @property
    def is_supplement(self) -> bool:
        return bool(self.supplement_reason and self.supplement_reason.strip())
