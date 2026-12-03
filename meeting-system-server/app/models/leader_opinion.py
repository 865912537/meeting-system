from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class LeaderOpinion(Base):
    __tablename__ = "leader_opinions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    meeting_id = Column(Integer, ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False, index=True)
    review_unit = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    feedback_at = Column(DateTime, default=datetime.now)
    reviewer = Column(String(50))
    attachment = Column(String(500))
    # 新增：审查单位(部门)/审查人(用户)关联 ID，文本字段保留兼容历史数据；creator_id 记录当前填写人
    review_unit_id = Column(Integer, ForeignKey("departments.id"))
    reviewer_id = Column(Integer, ForeignKey("users.id"))
    creator_id = Column(Integer, ForeignKey("users.id"))
    # 流转状态：status=处理状态，participant_status=当前负责人签收/反馈状态
    status = Column(String(20), default="pending", index=True)
    participant_status = Column(String(20), default="signed", index=True)
    signed_at = Column(DateTime)
    signed_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    review_unit_dept = relationship("Department", foreign_keys=[review_unit_id])
    reviewer_user = relationship("User", foreign_keys=[reviewer_id])
    creator = relationship("User", foreign_keys=[creator_id])
    signed_by_user = relationship("User", foreign_keys=[signed_by])
