from datetime import datetime

from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class ProjectInfo(Base):
    __tablename__ = "project_infos"

    id = Column(Integer, primary_key=True, autoincrement=True)
    meeting_id = Column(Integer, ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    road_name = Column(String(200))
    owner_unit = Column(String(200))
    design_unit = Column(String(200))
    build_attribute = Column(String(50))
    road_grade = Column(String(50))
    design_mileage = Column(Numeric(10, 2))
    start_point = Column(String(200))
    end_point = Column(String(200))
    plan_start_date = Column(Date)
    build_period = Column(String(100))
    custom_data = Column(Text, default="{}", comment="自定义基础数据字段的 JSON 值")
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    meeting = relationship("Meeting", back_populates="project_info")
