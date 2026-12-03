from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String, Text

from app.database import Base


class OperationLog(Base):
    __tablename__ = "operation_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False, index=True)
    username = Column(String(50), nullable=False)
    real_name = Column(String(50), nullable=False)
    department_id = Column(Integer)
    department_name = Column(String(100))
    role_id = Column(Integer)
    role_name = Column(String(50))
    module = Column(String(50), nullable=False, index=True)
    action = Column(String(50), nullable=False)
    resource_type = Column(String(50))
    resource_id = Column(Integer)
    resource_name = Column(String(200))
    request_method = Column(String(10))
    request_path = Column(String(200))
    request_params = Column(Text)
    response_code = Column(Integer)
    ip_address = Column(String(50))
    user_agent = Column(String(500))
    status = Column(String(20), default="success")
    error_message = Column(Text)
    duration = Column(Integer)
    created_at = Column(DateTime, default=datetime.now, index=True)
