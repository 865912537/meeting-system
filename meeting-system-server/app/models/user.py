from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    real_name = Column(String(50), nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False, index=True)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False)
    phone = Column(String(20), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    department = relationship("Department")
    role = relationship("Role", back_populates="users")
    # 多角色：role_id 保留为「主角色」，兼容旧数据与旧客户端
    role_links = relationship("UserRole", back_populates="user", cascade="all, delete-orphan")

    @property
    def all_roles(self) -> list:
        """全部角色；无关联记录时回退到主角色，保证旧库兼容。"""
        linked = [link.role for link in (self.role_links or []) if link.role]
        if linked:
            return linked
        return [self.role] if self.role else []

    @property
    def role_codes(self) -> list[str]:
        return [r.code for r in self.all_roles if r.code]

    @property
    def role_ids(self) -> list[int]:
        return [r.id for r in self.all_roles]

    @property
    def role_code(self) -> str:
        """兼容旧调用：返回主角色编码；权限判断请使用 role_codes。"""
        return self.role.code if self.role else ""
