from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text

from app.database import Base


class OpinionFlowRecord(Base):
    __tablename__ = "opinion_flow_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    opinion_id = Column(Integer, nullable=False, index=True)
    # 区分记录归属：member=参会人意见，leader=参会负责人意见（两类 id 会重叠）
    opinion_type = Column(String(20), default="member", index=True)
    operator_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action = Column(String(30), nullable=False)
    from_status = Column(String(20))
    to_status = Column(String(20))
    remark = Column(Text)
    created_at = Column(DateTime, default=datetime.now)
