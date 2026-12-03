from pydantic import BaseModel, Field


class RoleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    code: str = Field(min_length=1, max_length=30)
    description: str | None = Field(default=None, max_length=200)
    is_dept_leader: bool = False
    is_meeting_leader: bool = False
    is_active: bool = True


class RoleUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=50)
    code: str | None = Field(default=None, min_length=1, max_length=30)
    description: str | None = Field(default=None, max_length=200)
    is_dept_leader: bool | None = None
    is_meeting_leader: bool | None = None
    is_active: bool | None = None


class PermissionGrant(BaseModel):
    permission_ids: list[int] = []
