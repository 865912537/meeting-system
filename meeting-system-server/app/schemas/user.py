from pydantic import BaseModel, Field


class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=50)
    password: str = Field(min_length=6, max_length=72)
    real_name: str = Field(min_length=1, max_length=50)
    department_id: int
    # 主角色，保留以兼容旧客户端；新客户端请传 role_ids
    role_id: int | None = None
    role_ids: list[int] = Field(default_factory=list)
    phone: str = Field(min_length=1, max_length=20)
    is_active: bool = True


class UserUpdate(BaseModel):
    username: str | None = Field(default=None, min_length=2, max_length=50)
    real_name: str | None = Field(default=None, max_length=50)
    department_id: int | None = None
    role_id: int | None = None
    role_ids: list[int] | None = None
    phone: str | None = Field(default=None, max_length=20)
    is_active: bool | None = None
    password: str | None = Field(default=None, max_length=72)
