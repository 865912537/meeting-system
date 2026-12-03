from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class MemberOpinion(Base):
    __tablename__ = "member_opinions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    meeting_id = Column(Integer, ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False, index=True)
    review_unit = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    feedback_at = Column(DateTime, default=datetime.now)
    reviewer = Column(String(50))
    attachment = Column(String(500))
    status = Column(String(20), default="pending", index=True)
    participant_status = Column(String(20), default="pending_sign", index=True)
    creator_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False, index=True)
    return_reason = Column(Text)
    locked_at = Column(DateTime)
    locked_by = Column(Integer, ForeignKey("users.id"))
    signed_at = Column(DateTime)
    signed_by = Column(Integer, ForeignKey("users.id"))
    # 来源部门指派记录：由部门负责人流转指派产生时记录，便于重新指派时清理
    dept_assignment_id = Column(Integer, ForeignKey("meeting_dept_assignments.id"), nullable=True)
    # 新增：审查单位(部门)/审查人(用户)关联 ID，文本字段保留兼容历史数据
    review_unit_id = Column(Integer, ForeignKey("departments.id"))
    reviewer_id = Column(Integer, ForeignKey("users.id"))
    # 补充意见：参会人自行追加的意见（区别于部门负责人指派生成）
    is_supplement = Column(Boolean, default=False, index=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    department = relationship("Department", foreign_keys=[department_id])
    review_unit_dept = relationship("Department", foreign_keys=[review_unit_id])
    reviewer_user = relationship("User", foreign_keys=[reviewer_id])
    creator = relationship("User", foreign_keys=[creator_id])
