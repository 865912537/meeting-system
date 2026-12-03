"""会议签收：被指派的部门或人员首次查看会议即自动签收。"""
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import relationship

from app.database import Base


class MeetingSignature(Base):
    __tablename__ = "meeting_signatures"
    __table_args__ = (
        UniqueConstraint("meeting_id", "target_type", "target_id", name="uq_meeting_signature"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    meeting_id = Column(Integer, ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False, index=True)
    # dept=参会部门 target_id 为部门ID；user=参会人员（负责人/参会人）target_id 为用户ID
    target_type = Column(String(10), nullable=False)
    target_id = Column(Integer, nullable=False)
    signer_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    signed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    meeting = relationship("Meeting", back_populates="signatures")
    signer = relationship("User", foreign_keys=[signer_id])
