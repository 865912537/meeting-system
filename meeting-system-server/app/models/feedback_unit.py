from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from app.database import Base


class FeedbackUnit(Base):
    __tablename__ = "feedback_units"

    id = Column(Integer, primary_key=True, autoincrement=True)
    meeting_id = Column(Integer, ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False, index=True)
    unit_name = Column(String(200), nullable=False)
    contact_person = Column(String(50))
    contact_info = Column(String(100))
    feedback_at = Column(DateTime, default=datetime.now)
    feedback_method = Column(String(50))
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
